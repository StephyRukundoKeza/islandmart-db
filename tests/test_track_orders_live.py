"""Tests for the live order tracker, with a fake database connection (no Redpanda or Postgres needed)."""
from datetime import datetime, timezone

from track_orders_live import FINAL_STAGE, find_stuck, latest_per_order, to_row, track_batch


def event(order_id=1, stage="packed", time="2026-12-31T09:00:00+00:00", event_id="e1"):
    return {"event_id": event_id, "order_id": order_id, "store_id": 3, "stage": stage, "event_time": time}


class FakeResult:
    def __init__(self, rowcount=1, rows=()):
        self.rowcount, self.rows = rowcount, list(rows)

    def fetchall(self):
        return self.rows


class FakeConnection:
    """Records each SQL statement and its parameters."""

    def __init__(self, rowcount=1, rows=()):
        self.rowcount, self.rows, self.statements = rowcount, rows, []

    def execute(self, statement, params):
        self.statements.append((str(statement), params))
        return FakeResult(self.rowcount, self.rows)


def test_to_row_turns_a_good_event_into_a_row():
    row = to_row(event())
    assert row["order_id"] == 1 and row["store_id"] == 3 and row["stage"] == "packed"
    assert row["stage_since"] == datetime(2026, 12, 31, 9, 0, tzinfo=timezone.utc)


def test_to_row_skips_broken_events_and_unknown_stages():
    assert to_row({"order_id": 1}) is None
    assert to_row(event(time="not a time")) is None
    assert to_row(event(stage="lost_in_space")) is None


def test_latest_per_order_keeps_the_newest_event_whatever_the_order():
    rows = [
        to_row(event(order_id=1, stage="shipped", time="2026-12-31T10:00:00+00:00")),
        to_row(event(order_id=1, stage="packed", time="2026-12-31T09:00:00+00:00")),
        to_row(event(order_id=2, stage="ordered")),
    ]
    latest = {row["order_id"]: row["stage"] for row in latest_per_order(rows)}
    assert latest == {1: "shipped", 2: "ordered"}


def test_track_batch_upserts_once_per_order_and_skips_broken_events():
    conn = FakeConnection()
    events = [event(order_id=1), event(order_id=1, stage="shipped", time="2026-12-31T10:00:00+00:00"),
              event(order_id=2), {"broken": True}]
    assert track_batch(conn, events) == 2
    assert len(conn.statements) == 2
    sql = conn.statements[0][0]
    assert "ON CONFLICT (order_id)" in sql and "order_tracker.stage_since < EXCLUDED.stage_since" in sql


def test_track_batch_counts_only_orders_that_really_moved():
    conn = FakeConnection(rowcount=0)
    assert track_batch(conn, [event()]) == 0


def test_find_stuck_passes_the_final_stage_and_hours_and_alerts_once():
    stuck = [(7, "packed", datetime(2026, 12, 29, tzinfo=timezone.utc))]
    conn = FakeConnection(rows=stuck)
    assert find_stuck(conn, hours=24) == stuck
    sql, params = conn.statements[0]
    assert params == {"final_stage": FINAL_STAGE, "hours": 24}
    assert "ON CONFLICT (order_id, stage) DO NOTHING" in sql and "RETURNING" in sql
