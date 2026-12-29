"""Tests for the bronze sink in consume_order_events.py: no Redpanda or Azurite needed."""
import io

import pyarrow.parquet as pq

from consume_order_events import blob_path, group_by_day, to_parquet, write_batch

EVENTS = [
    {"event_id": "a", "order_id": 1, "stage": "packed", "event_time": "2026-12-29T23:59:00+00:00"},
    {"event_id": "b", "order_id": 2, "stage": "shipped", "event_time": "2026-12-30T00:01:00+00:00"},
    {"event_id": "c", "order_id": 1, "stage": "shipped", "event_time": "2026-12-30T08:00:00+00:00"},
]


class FakeContainer:
    """Pretends to be the bronze container: keeps uploaded files in a dict."""

    def __init__(self):
        self.files = {}

    def upload_blob(self, name, data, overwrite=False):
        self.files[name] = data


def test_events_are_split_by_the_day_they_happened():
    days = group_by_day(EVENTS)

    assert sorted(days) == ["2026-12-29", "2026-12-30"]
    assert [e["event_id"] for e in days["2026-12-30"]] == ["b", "c"]


def test_parquet_keeps_every_event_and_column():
    table = pq.read_table(io.BytesIO(to_parquet(EVENTS)))

    assert table.num_rows == 3
    assert table.column_names == ["event_id", "order_id", "stage", "event_time"]


def test_files_land_in_one_folder_per_day():
    assert blob_path("2026-12-30", "abc") == "islandmart/order_events/event_date=2026-12-30/part-abc.parquet"


def test_a_batch_writes_one_file_per_day():
    container = FakeContainer()

    paths = write_batch(container, EVENTS)

    assert len(paths) == 2
    assert sum(pq.read_table(io.BytesIO(data)).num_rows for data in container.files.values()) == 3