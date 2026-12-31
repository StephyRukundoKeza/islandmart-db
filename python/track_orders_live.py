"""Live order tracker: reads order events from Redpanda, keeps one row per order with its latest stage in Postgres, and alerts staff about orders stuck at one stage too long."""
import argparse
import json
import os
import time
from datetime import datetime

from sqlalchemy import text

from common import engine
from move_orders import STAGES

TOPIC = "order-events"
GROUP_ID = "order-tracker"
BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "127.0.0.1:29092")
FINAL_STAGE = "delivered"
CHECK_EVERY_SECONDS = 60

UPSERT_SQL = """
INSERT INTO order_tracker (order_id, store_id, stage, stage_since, last_event_id, updated_at)
VALUES (:order_id, :store_id, :stage, :stage_since, :event_id, now())
ON CONFLICT (order_id) DO UPDATE SET
    store_id = EXCLUDED.store_id,
    stage = EXCLUDED.stage,
    stage_since = EXCLUDED.stage_since,
    last_event_id = EXCLUDED.last_event_id,
    updated_at = now()
WHERE order_tracker.stage_since < EXCLUDED.stage_since
"""

STUCK_SQL = """
INSERT INTO stuck_order_alerts (order_id, stage, stage_since)
SELECT order_id, stage, stage_since
FROM order_tracker
WHERE stage <> :final_stage
  AND stage_since < now() - make_interval(hours => :hours)
ON CONFLICT (order_id, stage) DO NOTHING
RETURNING order_id, stage, stage_since
"""


def to_row(event):
    """The event as a row for order_tracker, or None if it is broken (so one bad message can't stop the tracker)."""
    try:
        if event["stage"] not in STAGES:
            return None
        return {
            "event_id": event["event_id"],
            "order_id": int(event["order_id"]),
            "store_id": int(event["store_id"]),
            "stage": event["stage"],
            "stage_since": datetime.fromisoformat(event["event_time"]),
        }
    except (KeyError, TypeError, ValueError):
        return None


def latest_per_order(rows):
    """Only the newest row of each order in a batch: fewer writes, and the order of messages inside a batch doesn't matter."""
    latest = {}
    for row in rows:
        current = latest.get(row["order_id"])
        if current is None or row["stage_since"] > current["stage_since"]:
            latest[row["order_id"]] = row
    return list(latest.values())


def track_batch(conn, events):
    """Upsert a batch of events into order_tracker; returns how many orders changed. Older or repeated events change nothing."""
    rows = latest_per_order(row for row in map(to_row, events) if row is not None)
    changed = 0
    for row in rows:
        changed += conn.execute(text(UPSERT_SQL), row).rowcount
    return changed


def find_stuck(conn, hours):
    """Record and return orders that have stayed at one stage (not delivered) longer than `hours`; each order is alerted once per stage."""
    return conn.execute(text(STUCK_SQL), {"final_stage": FINAL_STAGE, "hours": hours}).fetchall()


def main():
    from kafka import KafkaConsumer

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--follow", action="store_true", help="Keep running and track new events as they arrive")
    parser.add_argument("--stuck-hours", type=int, default=24, help="Hours at one stage before an order counts as stuck")
    args = parser.parse_args()

    consumer = KafkaConsumer(
        TOPIC,
        bootstrap_servers=BOOTSTRAP,
        group_id=GROUP_ID,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )

    last_check = 0.0
    try:
        while True:
            records = consumer.poll(timeout_ms=5000, max_records=500)
            events = [message.value for batch in records.values() for message in batch]
            if events:
                with engine.begin() as conn:
                    changed = track_batch(conn, events)
                consumer.commit()
                print(f"Read {len(events)} events, {changed} order(s) moved in the tracker")

            if not args.follow or time.monotonic() - last_check >= CHECK_EVERY_SECONDS:
                with engine.begin() as conn:
                    for order_id, stage, since in find_stuck(conn, args.stuck_hours):
                        print(f"STUCK: order {order_id} has been '{stage}' since {since:%Y-%m-%d %H:%M} (over {args.stuck_hours}h)")
                last_check = time.monotonic()

            if not events and not args.follow:
                break
    except KeyboardInterrupt:
        print("Tracker stopped")
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
