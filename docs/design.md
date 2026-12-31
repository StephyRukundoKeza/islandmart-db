# IslandMart v2: design doc

## 1. Problem and goals

IslandMart is a Mauritian online shop. Its data is used by two groups: the buyers, and the staff of IslandMart (the manager, the warehouse and customer support).

People buy things online but are never sure the item will come in the size they asked for or expected (Temu is a good example), whether it is safe and won't arrive broken, or whether it will reach them on time. If they want to complain, it is often hard to get a refund. Today, IslandMart's data is spread across its Postgres database, a supplier API and product reviews, so staff only find these problems late, when customers complain, and nobody can see them early.

IslandMart v2 is the data platform that lets staff see these problems early and lets buyers see honest information. A data platform does not fix a late delivery or a wrong size by itself; it shows where things go wrong so staff can fix them.

Questions it answers:
- Manager: What did we sell today and this month, by store and category?
- Warehouse: Which products will run out soon? (live stock)
- Customer support: Which products get complaints about size, quality or breakage?
- Buyers: Where is my order right now? Has this product had breakage reports? Find me something for X, even if I don't know its name.

### Out of scope (on purpose, so v2 can be finished)
- Physical size checks in the warehouse and collecting customers' body measurements (warehouse hardware and app work; body measurements are sensitive personal data).
- Fixing the problems themselves (changing suppliers or couriers is the business's job).
- Machine-learning predictions (v2 reports what happened and what is happening now).
- A permanent cloud deployment (it runs locally for $0; the cloud mapping is documented and was tested once).

## 2. Requirements

### What the system must do
1. Load sales, products, customers and supplier products with reviews every day, without duplicates.
2. Protect personal data: customer emails are hashed and names and phone numbers are dropped before analysts can see them.
3. Data contract: every product must have its size or dimensions filled in (a dbt test fails otherwise).
4. Flag products with problems from their reviews:
   - Breakage: when more than 5 customers who bought the item report it arrived broken within 30 days, a warning is shown to buyers automatically, in factual words ("6 customers reported this item arrived damaged in the last 30 days"), and staff are alerted at the same moment. Staff mark it resolved once fixed, and the warning goes away.
   - Size: products whose reviews often say "too small", "too big" or "not as described" are flagged for staff to check the size information.
5. Track orders live: each order sends an event at each stage (ordered, packed, shipped, out for delivery, delivered), so buyers see where their order is, and staff are alerted when an order is stuck at one stage too long.
6. Show live stock by querying the shop database directly, with no copy (Zero-ETL).
7. Semantic search over products (done in v1.5: pgvector).
8. If time allows: refund events (requested, approved, paid) and a "days to refund" number.

### How well it must do it
- Freshness: sales and review flags are updated daily; order tracking and live stock within minutes.
- Reliability: re-runs and backfills never create duplicates; a failed check stops the pipeline and alerts.
- Quality: every model is tested; every pull request runs lint and tests in CI.
- Privacy: no personal data in analyst tables, checked by a test every day.
- Cost: $0 (runs on a laptop with Docker).

## 3. Current state (v1)

v1 is a daily ELT pipeline on a laptop, at $0:

- Sources: the DummyJSON REST API (supplier products and reviews), the IslandMart Postgres database (sales, customers, products) and a messy products CSV.
- Ingestion: dlt loads the API and Postgres incrementally, with merges, so re-runs never create duplicates. The CSV is cleaned with Python before it is loaded into Postgres (ETL).
- Storage: a DuckDB warehouse. The same data was also loaded to Azure Data Lake Storage Gen2 (developed against Azurite) and copied with an Azure Data Factory pipeline, then the cloud resources were removed.
- Transformation: dbt, in three layers: staging, intermediate and marts.
- Model: a star schema with fct_orders (incremental) and dim_customer, dim_product, dim_store and dim_date; customers_snapshot keeps customer history (SCD Type 2).
- Orchestration: Airflow 3 runs islandmart_elt_daily every day: Soda source checks, load the API, load Postgres, dbt build, dbt test.
- Quality and privacy: Soda checks on the source (a duplicate ID stops the pipeline, stale data warns), dbt tests on every model, and a daily test that no dbt table holds personal data. Emails are hashed with a salted SHA-256 in dbt staging, and names and phones are dropped; analysts get a separate database with only approved, PII-free tables.
- Serving: a Streamlit dashboard, the analysts' DuckDB file, and semantic search over products (pgvector).
- Operations: Docker Compose, a Makefile, and pre-commit plus GitHub Actions CI on every pull request.

What v1 does not have yet: live order tracking, review-based product flags, Zero-ETL live stock inside the pipeline, and masking personal data before it lands (raw emails still reach the warehouse's raw layer).

## 4. Architecture (v2)

```mermaid
flowchart LR
    subgraph Sources
        API["DummyJSON API<br/>products + reviews"]
        PG["IslandMart Postgres<br/>sales, customers, stock"]
        EV["Order events<br/>ordered to delivered"]
    end

    subgraph Ingestion
        DLT["dlt<br/>ELT, incremental"]
        ETL["Customers ETL (DuckDB)<br/>masks PII before landing"]
        RP["Redpanda topic<br/>order-events"]
        SS["Spark Structured Streaming<br/>order status + stuck orders"]
    end

    subgraph Storage
        LAKE["Lake: Parquet<br/>Azurite / ADLS Gen2"]
        DW["DuckDB warehouse"]
    end

    subgraph Transform
        DBT["dbt: staging, intermediate, marts<br/>sales, product flags, order status"]
    end

    subgraph Serving
        DASH["Streamlit dashboard<br/>sales, live stock, flags, orders"]
        ANA["Analysts' DuckDB<br/>PII-free tables only"]
        SEARCH["Postgres + pgvector<br/>search + breakage warnings"]
        ALERT["Staff alerts<br/>breakage, stuck orders, failed checks"]
    end

    API --> DLT
    PG -- sales, products --> DLT
    PG -- customers --> ETL
    EV --> RP --> SS
    DLT --> LAKE
    ETL --> LAKE
    SS --> LAKE
    LAKE --> DW --> DBT
    DBT --> DASH
    DBT --> ANA
    DBT --> SEARCH
    DBT --> ALERT
    SS --> ALERT
    PG -. "Zero-ETL: live stock, no copy" .-> DASH
```

Airflow 3 schedules the daily jobs (Soda checks, dlt, the customers ETL, dbt build and test, publish to analysts, embeddings). The stream runs continuously. Terraform creates the lake storage, Docker Compose runs every service, and GitHub Actions tests every pull request.

How to read it: left to right is the journey from sources to the people who use the data. Solid arrows copy data; the dotted arrow is Zero-ETL, where the dashboard reads Postgres live with nothing copied. Staff alerts come from two places: daily problems (breakage flags, failed tests) from dbt, and orders stuck right now from the stream, because they can't wait until tomorrow.

## 5. Data model

The grain of a table is what one row means. Getting it right is what keeps every number correct.

### v1 tables (star schema)
| Table | Grain (one row = ...) | Key columns |
|---|---|---|
| fct_orders | one sale: one product sold in one order | sale_id, date_key, product_key, store_key, customer_key, quantity, unit_price_mur, sales_amount_mur |
| dim_customer | one version of a customer (SCD Type 2: a new row when their details change) | customer_key, customer_id, email_hash, town, loyalty_tier, valid_from, valid_to, is_current |
| dim_product | one product | product_key, product_name, category, price_mur |
| dim_store | one store | store_key, store_name, town, store_type |
| dim_date | one day | date_key, day_name, month, year, is_weekend, is_public_holiday |

### New in v2
| Table | Grain (one row = ...) | Key columns | Used for |
|---|---|---|---|
| fct_order_events | one stage that one order reached (an order going through 5 stages has 5 rows) | order_id, stage, happened_at | history of every order; how long each stage takes |
| order_status_current | one order, at its latest stage (the newest event per order, ROW_NUMBER = 1) | order_id, current_stage, since, is_stuck | the buyer's tracker; stuck-order alerts |
| product_quality_flags | one product | product_id, breakage_reports_30d, size_complaints_30d, show_breakage_warning, warning_text, resolved_at | breakage warnings for buyers (more than 5 reports in 30 days); size checks for staff |
| product_embeddings | one product (model_name records which model made its vector) | product_id, model_name, embedding (384 numbers), updated_at | semantic search |
| live stock (Zero-ETL view) | one product, read live from Postgres | product_id, stock_qty | warehouse: what will run out soon |

Example: order 501 goes ordered, packed, shipped, out for delivery, delivered. That is 5 rows in fct_order_events, but 1 row in order_status_current ("shipped since Tue 09:00" when the buyer checks on Tuesday).

## 6. Pipeline design decisions

Each source uses the design that fits it best (privacy, cost, freshness, flexibility):

| Data | Design | Why |
|---|---|---|
| Sales, products, supplier products and reviews | ELT with dlt, then dbt | No sensitive fields, and keeping the raw data means models can be rebuilt or changed any time. |
| Customers | ETL with DuckDB: hash emails and drop names, phones and addresses before landing | Raw emails must never reach the warehouse. v1 hashed them in dbt staging, so the raw layer still held them; v2 closes that gap. DuckDB uses the same sha256 as dbt, so v1 and v2 hashes match. |
| Order events | Streaming: the outbox pattern into Redpanda, a bronze sink, then Spark Structured Streaming for stuck orders | Events arrive one by one, and buyers and staff need minutes, not tomorrow. A stuck order found the next day is too late. |
| Live stock | Zero-ETL: DuckDB attaches Postgres and reads it live | Stock changes every minute; a daily copy would be stale, and reading in place means nothing to build or maintain. |
| Product flags | dbt mart on reviews, plus semantic search for complaints worded differently ("cracked", "smashed in the box") | Reviews arrive daily with the API, so daily flags are enough. |

For every batch pipeline:
- Incremental: a watermark (updated_at or the newest ID) so only new or changed rows are processed; it moves forward only after a successful load.
- Idempotent: merges or upserts on a real key, so re-runs and overlaps never create duplicates.
- Backfill: each pipeline accepts a date range, so past months can be reloaded safely.
- The stream keys events by order_id, so all events of one order stay in order, and uses a watermark for late events.

## 7. SLAs and data quality

| What | Target | If missed |
|---|---|---|
| Sales, dashboard and analysts' tables | Updated by 07:00 every day | Airflow alerts; the dashboard shows the last update time |
| Product flags and breakage warnings | Updated daily | Staff alert |
| Order tracking | Within 5 minutes of an event | Stream health check alerts |
| Stuck orders | Staff alerted within 5 minutes once an order passes its stage limit (for example, packed for over 24 hours) | Stream health check alerts |
| Live stock | Real time (read live from Postgres) | The dashboard shows an error if Postgres can't be reached |

Quality checks:
- Before loading: Soda checks on the source (a duplicate ID stops the pipeline; stale data warns).
- After building: dbt tests on every model (unique, not null, relationships, accepted values, a size data contract) and a daily test that no dbt table holds personal data.
- Code: every pull request runs sqlfluff, pytest and a secrets guard in GitHub Actions.

## 8. Cost, risks and plan

### Cost
- Local: $0. Everything runs on a laptop with Docker; the embedding model is free and local.
- If deployed to Azure (estimate): a few GB in ADLS Gen2 costs well under 1 USD a month. The real cost would be compute (running Airflow, Spark and Redpanda all day), which is why v2 stays local and the cloud mapping is only documented.

### Risks
| Risk | How it is handled |
|---|---|
| The laptop runs out of memory (Spark, Airflow and Redpanda together) | Run the stream only when needed; small Spark shuffle partitions; start services with the Makefile |
| Order events are generated, not real | Realistic stages and timings, documented as synthetic |
| A personal-data leak | The customers ETL masks before landing, plus the daily PII test and the analysts' database |
| Unfair breakage warnings | More than 5 reports in 30 days, factual wording, staff alerted, resolved flag |
| The plan slips (it slipped twice already) | Out-of-scope list; one feature per day; refunds only if time allows |

### Plan (Days 37 to 48)
| Day | Work |
|---|---|
| 37 | Setup and Terraform (lake storage) |
| 38 | ELT updates and the order-events stream |
| 39 | Customers ETL (PII masked before landing), order events bronze to silver, and Zero-ETL live stock |
| 40-41 | dbt: new staging, dimensions, facts and marts (order events, product flags) |
| 42 | Tests, data contracts, docs and the live order tracker |
| 43 | Orchestration and reliability (Airflow, alerts, backfills) |
| 44 | Quality checks and the dashboard (flags, orders, live stock) |
| 45 | AI search in the pipeline and CI/CD |
| 46-48 | Documentation, demo video, CV and interview prep |

## Decision log

Changes made while building, with the reason, so the doc stays true:

| Date | Change | Why |
|---|---|---|
| 27 Dec | Order events replace the clickstream | They answer real customer worries (where is my order, stuck orders); clicks didn't |
| 29 Dec | Terraform owns only the new local pieces (network, Azurite, Redpanda); Docker Compose keeps Postgres and pgAdmin | One owner per container, so the two tools never fight, and nothing that worked broke |
| 29 Dec | Order events go through an outbox table in Postgres before Redpanda | A crash between saving an order and sending its event would lose the event; with the outbox, an event can be sent twice but never lost |
| 30 Dec | Customers ETL uses DuckDB instead of Spark | Spark was already shown in IslandRide on 5.3 million rows; for 500 customers DuckDB is the right size, and it shares dbt's exact sha256, so hashes match by construction |
| 31 Dec | Order events bronze to silver use DuckDB, not Spark | DuckDB reads the lake directly and removes duplicates in one query; Spark is for data that outgrows one machine |
| 31 Dec | dbt reads silver through a copy in the warehouse (`load_silver_to_warehouse.py`) instead of reading the lake directly | Works the same in dbt Fusion and in Airflow's container; the copy only holds masked data |
| 31 Dec | Raw customers removed from the warehouse; `dim_customer` built from masked silver only | Closes requirement 2 completely: analytics knows customers only by ID and hash |
| 31 Dec | The live order tracker is a Python consumer (second consumer group) writing to Postgres, not Spark Structured Streaming | Light on a laptop already running Redpanda and Docker; Spark was already shown in IslandRide; the upsert and once-per-stage alerts give the same guarantees for this volume |
| 31 Dec | `fct_order_events` uses `on_schema_change: append_new_columns` instead of `fail` | dbt Fusion compares type spellings (`BIGINT` vs `bigint`), so `fail` stopped every incremental run even with correct types; the model contract still checks names and types |
