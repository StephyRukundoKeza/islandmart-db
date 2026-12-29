-- 03_setup_outbox.sql
-- The outbox: the shop's app writes each order event here in the same transaction as the order change,
-- and a relay sends it to Redpanda afterwards. An order can never move without its event being kept.
-- Safe to run again.

CREATE TABLE IF NOT EXISTS order_events_outbox (
    event_id    UUID PRIMARY KEY,
    order_id    BIGINT NOT NULL,
    store_id    INT NOT NULL,
    stage       TEXT NOT NULL,
    event_time  TIMESTAMPTZ NOT NULL,
    sent_at     TIMESTAMPTZ
);

-- Finds the events still waiting to be sent quickly, however big the table grows
CREATE INDEX IF NOT EXISTS order_events_outbox_unsent
    ON order_events_outbox (event_time) WHERE sent_at IS NULL;

SELECT count(*) AS waiting_to_send FROM order_events_outbox WHERE sent_at IS NULL;