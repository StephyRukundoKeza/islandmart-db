"""Bronze sink: reads order events from Redpanda and writes them as Parquet files into the lake's bronze layer, one folder per day."""
import argparse
import io
import json
import os
import uuid
from collections import defaultdict

import pyarrow as pa
import pyarrow.parquet as pq
from azure.storage.blob import BlobServiceClient
from dotenv import load_dotenv

load_dotenv()
TOPIC = "order-events"
GROUP_ID = "order-events-bronze"
BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "127.0.0.1:29092")
CONTAINER = "bronze"
PREFIX = "islandmart/order_events"


def group_by_day(events):
    """Split events by the day they happened (the first 10 characters of event_time, YYYY-MM-DD)."""
    days = defaultdict(list)
    for event in events:
        days[event["event_time"][:10]].append(event)
    return dict(days)


def to_parquet(events):
    """The events as the bytes of one Parquet file."""
    buffer = io.BytesIO()
    pq.write_table(pa.Table.from_pylist(events), buffer)
    return buffer.getvalue()


def blob_path(day, batch_id):
    """Where a batch lands, partitioned by day so later jobs can read just the days they need."""
    return f"{PREFIX}/event_date={day}/part-{batch_id}.parquet"


def write_batch(container_client, events):
    """Write one Parquet file per day in this batch; returns the paths written."""
    batch_id = uuid.uuid4().hex
    paths = []
    for day, day_events in group_by_day(events).items():
        path = blob_path(day, batch_id)
        container_client.upload_blob(path, to_parquet(day_events), overwrite=True)
        paths.append(path)
    return paths


def connection_string():
    return json.loads(os.environ["DESTINATION__FILESYSTEM__KWARGS"])["connection_string"]


def main():
    from kafka import KafkaConsumer

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--follow", action="store_true", help="Keep running and write new events as they arrive")
    args = parser.parse_args()

    consumer = KafkaConsumer(
        TOPIC,
        bootstrap_servers=BOOTSTRAP,
        group_id=GROUP_ID,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )
    container = BlobServiceClient.from_connection_string(connection_string()).get_container_client(CONTAINER)

    while True:
        records = consumer.poll(timeout_ms=5000, max_records=500)
        events = [message.value for batch in records.values() for message in batch]
        if events:
            paths = write_batch(container, events)
            consumer.commit()
            print(f"Wrote {len(events)} events to {len(paths)} file(s): {paths}")
        elif not args.follow:
            break
    consumer.close()


if __name__ == "__main__":
    main()
