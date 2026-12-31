"""Tests for the order workflow and the outbox relay, with fake database and Redpanda objects."""
from datetime import datetime, timezone

import pytest

from move_orders import STAGES, move_order, next_stage
from relay_outbox import relay_batch, to_message


class FakeResult:
    def __init__(self, rowcount=0, rows=()):
        self.rowcount, self.rows = rowcount, list(rows)

    def fetchall(self):
        return self.rows


class FakeConnection:
    """Records each SQL statement; answers the UPDATE with `rowcount` and the SELECT with `rows`."""

    def __init__(self, rowcount=1, rows=()):
        self.rowcount, self.rows, self.statements = rowcount, rows, []

    def execute(self, statement, params):
        sql = str(statement).strip().split()[0].upper()
        self.statements.append((sql, params))
        return FakeResult(rowcount=self.rowcount, rows=self.rows)


class FakeProducer:
    def __init__(self):
        self.sent, self.flushed = [], False

    def send(self, topic, key, value):
        self.sent.append((key, value))

    def flush(self):
        self.flushed = True


def test_orders_move_forward_one_stage_at_a_time():
    assert [next_stage(s) for s in STAGES] == ["packed", "shipped", "out_for_delivery", "delivered", None]


def test_an_unknown_stage_is_refused():
    with pytest.raises(ValueError):
        next_stage("lost_in_the_post")


def test_a_move_writes_the_order_and_its_outbox_event_together():
    conn = FakeConnection(rowcount=1)

    event = move_order(conn, 501, 3, "packed")

    assert event["stage"] == "shipped"
    assert [sql for sql, _ in conn.statements] == ["UPDATE", "INSERT"]


def test_an_order_moved_by_someone_else_writes_no_event():
    conn = FakeConnection(rowcount=0)

    assert move_order(conn, 501, 3, "packed") is None
    assert [sql for sql, _ in conn.statements] == ["UPDATE"]


def test_message_is_keyed_by_order_id():
    when = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)

    key, value = to_message("e-1", 501, 3, "shipped", when)

    assert key == "501"
    assert value["event_time"] == "2026-12-29T10:00:00+00:00"


def test_events_are_marked_sent_only_after_redpanda_confirms():
    when = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
    conn = FakeConnection(rows=[("e-1", 501, 3, "shipped", when), ("e-2", 502, 1, "packed", when)])
    producer = FakeProducer()

    assert relay_batch(conn, producer) == 2
    assert producer.flushed
    assert [sql for sql, _ in conn.statements] == ["SELECT", "UPDATE"]
    assert conn.statements[1][1] == {"ids": ["e-1", "e-2"]}


def test_nothing_waiting_means_nothing_marked():
    conn = FakeConnection(rows=[])

    assert relay_batch(conn, FakeProducer()) == 0
    assert [sql for sql, _ in conn.statements] == ["SELECT"]