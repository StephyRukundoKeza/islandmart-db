-- 04_setup_order_tracker.sql
-- The live order tracker: a stream consumer keeps one row per order with its latest stage,
-- so buyers and staff see where an order is within seconds, not the next day.
-- Stuck orders get one alert per stage, so staff are not alerted again every minute.
-- Safe to run again.

CREATE TABLE IF NOT EXISTS order_tracker (
    order_id       BIGINT PRIMARY KEY,
    store_id       INT NOT NULL,
    stage          TEXT NOT NULL,
    stage_since    TIMESTAMPTZ NOT NULL,
    last_event_id  UUID NOT NULL,
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS stuck_order_alerts (
    order_id     BIGINT NOT NULL,
    stage        TEXT NOT NULL,
    stage_since  TIMESTAMPTZ NOT NULL,
    alerted_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (order_id, stage)
);

SELECT
    (SELECT count(*) FROM order_tracker)      AS orders_tracked,
    (SELECT count(*) FROM stuck_order_alerts) AS stuck_alerts;
