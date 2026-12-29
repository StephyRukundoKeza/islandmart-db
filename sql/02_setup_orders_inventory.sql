-- 02_setup_orders_inventory.sql
-- IslandMart v2: adds online orders, stock per store and customer addresses (PII) to the app database.
-- Safe to run again: it drops and recreates orders and inventory, and only fills addresses that are missing.

DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS inventory;

CREATE TABLE orders (
    order_id     BIGSERIAL PRIMARY KEY,
    customer_id  INT NOT NULL,
    store_id     INT NOT NULL,
    ordered_at   TIMESTAMPTZ NOT NULL,
    status       TEXT NOT NULL CHECK (status IN ('ordered', 'packed', 'shipped', 'out_for_delivery', 'delivered')),
    updated_at   TIMESTAMPTZ NOT NULL
);

CREATE TABLE inventory (
    store_id    INT NOT NULL,
    product_id  INT NOT NULL,
    stock_qty   INT NOT NULL CHECK (stock_qty >= 0),
    updated_at  TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (store_id, product_id)
);

SELECT setseed(0.42);   -- same "random" data every time

-- 2,000 online orders in December 2026: older orders are further along
INSERT INTO orders (customer_id, store_id, ordered_at, status, updated_at)
SELECT
    1 + floor(random() * 500)::int,
    1 + floor(random() * 5)::int,
    o.ordered_at,
    CASE
        WHEN o.age_days >= 5 THEN 'delivered'
        WHEN o.age_days >= 3 THEN 'out_for_delivery'
        WHEN o.age_days >= 2 THEN 'shipped'
        WHEN o.age_days >= 1 THEN 'packed'
        ELSE 'ordered'
    END,
    o.ordered_at + least(o.age_days, 5) * INTERVAL '1 day'
FROM (
    SELECT
        t.ordered_at,
        floor(extract(epoch FROM (TIMESTAMPTZ '2026-12-28 12:00:00+04' - t.ordered_at)) / 86400)::int AS age_days
    FROM (
        SELECT TIMESTAMPTZ '2026-12-01 08:00:00+04' + random() * INTERVAL '27 days' AS ordered_at
        FROM generate_series(1, 2000)
    ) AS t
) AS o;

-- Stock of every product in each of the 5 stores (some at 0, so "out of stock" exists)
INSERT INTO inventory (store_id, product_id, stock_qty, updated_at)
SELECT
    s.store_id,
    p.product_id,
    CASE WHEN random() < 0.05 THEN 0 ELSE floor(random() * 200)::int END,
    TIMESTAMPTZ '2026-12-28 08:00:00+04'
FROM generate_series(1, 5) AS s(store_id)
CROSS JOIN (SELECT DISTINCT product_id FROM products) AS p;

-- Customer addresses: personal data that v2 masks with Spark before it lands
ALTER TABLE customers ADD COLUMN IF NOT EXISTS address TEXT;

UPDATE customers
SET address = (1 + floor(random() * 200)::int) || ' '
    || (ARRAY['Royal Road', 'La Paix Street', 'Sir Seewoosagur Ramgoolam Street', 'Avenue des Flamboyants',
              'Rue Labourdonnais', 'Impasse Ste Anne', 'Morcellement Swan', 'Avenue Victoria'])[1 + floor(random() * 8)::int]
    || ', ' || town
WHERE address IS NULL;

-- The database sets updated_at on every update, so incremental loads never miss a change
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $$
BEGIN
    NEW.updated_at = now();   -- NEW is the row as it will be saved
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER orders_set_updated_at
    BEFORE UPDATE ON orders
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE OR REPLACE TRIGGER inventory_set_updated_at
    BEFORE UPDATE ON inventory
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

ANALYZE orders;
ANALYZE inventory;
ANALYZE customers;

SELECT
    (SELECT count(*) FROM orders)                                  AS orders,
    (SELECT count(*) FROM orders WHERE status <> 'delivered')      AS orders_in_progress,
    (SELECT count(*) FROM inventory)                               AS inventory_rows,
    (SELECT count(*) FROM inventory WHERE stock_qty = 0)           AS out_of_stock,
    (SELECT count(*) FROM customers WHERE address IS NULL)         AS customers_without_address;