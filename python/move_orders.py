"""Plays the shop's app: moves in-progress orders one stage forward and, in the same transaction, writes each move to the outbox."""
import argparse
import uuid
from datetime import datetime, timezone

from sqlalchemy import text

from common import engine

STAGES = ["ordered", "packed", "shipped", "out_for_delivery", "delivered"]

PICK_SQL = "SELECT order_id, store_id, status FROM orders WHERE status <> 'delivered' ORDER BY random() LIMIT :n"
MOVE_SQL = "UPDATE orders SET status = :stage WHERE order_id = :order_id AND status = :current"
OUTBOX_SQL = """
INSERT INTO order_events_outbox (event_id, order_id, store_id, stage, event_time)
VALUES (:event_id, :order_id, :store_id, :stage, :event_time)
"""


def next_stage(stage):
    """The stage after `stage`, or None once delivered: orders only move forward, one stage at a time."""
    position = STAGES.index(stage)
    return STAGES[position + 1] if position + 1 < len(STAGES) else None


def make_event(order_id, store_id, stage, now=None):
    return {
        "event_id": str(uuid.uuid4()),
        "order_id": order_id,
        "store_id": store_id,
        "stage": stage,
        "event_time": now or datetime.now(timezone.utc),
    }


def move_order(conn, order_id, store_id, current):
    """Move one order forward and record the event, both in the caller's transaction; returns the event, or None if it had already moved."""
    stage = next_stage(current)
    moved = conn.execute(text(MOVE_SQL), {"stage": stage, "order_id": order_id, "current": current}).rowcount
    if not moved:
        return None
    event = make_event(order_id, store_id, stage)
    conn.execute(text(OUTBOX_SQL), event)
    return event


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--moves", type=int, default=20, help="How many orders to move one stage forward")
    args = parser.parse_args()

    with engine.connect() as conn:
        orders = conn.execute(text(PICK_SQL), {"n": args.moves}).fetchall()

    for order_id, store_id, current in orders:
        with engine.begin() as conn:
            event = move_order(conn, order_id, store_id, current)
        if event:
            print(f"order {order_id}: {current} -> {event['stage']}")


if __name__ == "__main__":
    main()