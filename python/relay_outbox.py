"""Outbox relay: sends the order events waiting in Postgres to Redpanda, and marks each one sent only after Redpanda confirms it."""
import argparse
import json
import os
import time

from sqlalchemy import text

from common import engine

TOPIC = "order-events"
BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "127.0.0.1:29092")
SCHEMA_VERSION = 1

UNSENT_SQL = """
SELECT event_id, order_id, store_id, stage, event_time
FROM order_events_outbox
WHERE sent_at IS NULL
ORDER BY event_time
LIMIT :n
FOR UPDATE SKIP LOCKED
"""
MARK_SENT_SQL = "UPDATE order_events_outbox SET sent_at = now() WHERE event_id = ANY(:ids)"


def to_message(event_id, order_id, store_id, stage, event_time):
    """The Kafka key (order_id, so one order's events stay in order) and the JSON value."""
    value = {
        "schema_version": SCHEMA_VERSION,
        "event_id": str(event_id),
        "order_id": order_id,
        "store_id": store_id,
        "stage": stage,
        "event_time": event_time.isoformat(),
    }
    return str(order_id), value


def relay_batch(conn, producer, batch_size=100):
    """Send one batch of unsent events, wait until Redpanda confirms them all, then mark them sent; returns how many."""
    rows = conn.execute(text(UNSENT_SQL), {"n": batch_size}).fetchall()
    for row in rows:
        key, value = to_message(*row)
        producer.send(TOPIC, key=key, value=value)
    producer.flush()
    if rows:
        conn.execute(text(MARK_SENT_SQL), {"ids": [row[0] for row in rows]})
    return len(rows)


def main():
    from kafka import KafkaProducer

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--follow", action="store_true", help="Keep running and send new events as they arrive")
    args = parser.parse_args()

    producer = KafkaProducer(
        bootstrap_servers=BOOTSTRAP,
        key_serializer=lambda k: k.encode("utf-8"),
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        acks="all",
    )
    while True:
        with engine.begin() as conn:
            sent = relay_batch(conn, producer)
        if sent:
            print(f"Sent {sent} events to {TOPIC}")
        elif not args.follow:
            break
        else:
            time.sleep(1)
    producer.close()


if __name__ == "__main__":
    main()