# IslandMart DB

IslandMart is a fictional goods shop in Mauritius, so this project was built to practise using Docker to run a database and connect multiple database GUIs to it. In this case, we have pgAdmin and DBeaver, both connected to one PostgreSQL database. It also loads and cleans data using all 3 pipeline designs, which are ETL, ELT and Zero-ETL, streams order events through Redpanda, and uses Airflow to have everything automated.

It is now being upgraded to IslandMart v2 (the capstone, on the `v2` branch): see the [design doc](docs/design.md) for the requirements, architecture, data model and plan, and the [Month 2 retrospective](docs/retro_month2.md).

## Stack
Postgres 17 with pgvector and pgAdmin in Docker Compose, Python (pandas + SQLAlchemy + requests + pyarrow + PyYAML), dlt, dbt, DuckDB, Airflow 3, Soda Core, Redpanda (Kafka), Azurite and Azure (ADLS Gen2, Data Factory), Terraform, sentence-transformers, Streamlit, pytest, sqlfluff, pre-commit, GitHub Actions, uv.

## Architecture

```mermaid
flowchart LR
    api[DummyJSON API] --> dltA[dlt: dlt_dummyjson.py]
    fx[Frankfurter API: currency rates] --> dltC[dlt: dlt_currency_rates.py]
    pg[(Postgres app DB: products, customers, sales, orders, inventory)] -- "no customers" --> dltB[dlt: dlt_islandmart_postgres.py]
    pg -- customers --> etl[ETL: etl_customers_silver.py masks PII] --> silver[(Lake silver: masked customers, clean order events)]
    silver --> loadS[load_silver_to_warehouse.py] --> raw
    soda{{Soda checks}} -. checks first .-> pg
    dltA --> raw[(DuckDB raw tables)]
    dltB --> raw
    dltC --> raw
    dltB --> lake[(Lake bronze: Azurite)]
    dltC --> lake
    pg -- "order moves via the outbox" --> relay[relay_outbox.py] --> rp[[Redpanda: order-events]] --> sink[consume_order_events.py] --> lake
    raw --> stg[dbt staging]
    stg --> snap[dbt snapshot: customers SCD2]
    stg --> int[dbt intermediate]
    snap --> int
    seeds[dbt seeds: stores, holidays] --> marts
    int --> marts[dbt marts: fct_orders + dims]
    marts --> dash[Streamlit dashboard]
    marts --> pub[publish_analytics.py] --> ana[(Analysts' DuckDB: no PII)]
    stg --> emb[embed_products.py] --> vec[(Postgres pgvector: semantic search)]
    airflow{{Airflow DAG, daily}} -. runs .-> soda
    airflow -. runs .-> dltA
    airflow -. runs .-> dltB
    airflow -. runs .-> stg
```

## Prerequisites

Install these before starting:
- [uv](https://docs.astral.sh/uv/) (Python and the project's packages)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Postgres, pgAdmin, Airflow, Azurite and Redpanda)
- [Terraform](https://developer.hashicorp.com/terraform/install) (creates the local lake and Redpanda)
- `make` (on Windows: `winget install GnuWin32.Make`, or run the commands under each target in the Makefile by hand)
- Git

## Quick start

1. Copy `.env.example` to `.env` and fill in the values, including your own secret `PII_SALT` (never share or commit it)
2. `make setup` (installs the packages and the pre-commit checks, which run on every commit)
3. `make up`, then run `sql/00_setup_sales.sql`, `sql/01_setup_customers.sql`, `sql/02_setup_orders_inventory.sql` and `sql/03_setup_outbox.sql` in Postgres
4. `make all` (load with dlt, build and test with dbt)
5. `make dashboard`, then open http://localhost:8501
6. Optional, to schedule it: `make airflow-build`, `make airflow-up`, then turn on `islandmart_elt_daily` at http://localhost:8080
7. Optional, for v2: `make lake-up` (local lake and Redpanda with Terraform), then `make move`, `make relay`, `make consume` for the order events

## Folder structure

    islandmart-db/
    ├── .github/workflows/  CI: lint and tests on every pull request
    ├── adf/                Azure Data Factory practice pipeline
    ├── airflow/            Airflow 3: custom image (Dockerfile), DAG in dags/
    ├── contracts/          data contract for the supplier products
    ├── docs/               v2 design doc, Month 2 retrospective, star schema, warehouse comparison
    ├── islandmart_dbt/     dbt project: staging, intermediate, marts, snapshots, seeds, tests
    ├── python/             dlt pipelines, order events (outbox, relay, bronze sink), semantic search, dashboard, Dagster, and earlier learning scripts
    ├── soda/               data quality checks on the source
    ├── sql/                Postgres setup scripts (tables, trigger, outbox) and SQL practice
    ├── terraform/          azure/ (cloud lake and Data Factory) and local/ (Docker: Azurite and Redpanda)
    ├── tests/              pytest tests (fake data and fake services, so CI needs no database)
    ├── docker-compose.yml  IslandMart Postgres + pgAdmin
    └── Makefile            shortcuts (make help)

## Data quality and reliability
- dbt tests: unique, not_null, accepted_values, relationships, singular tests (amount = quantity x price, one current version per customer, raw vs staging row counts, valid quantities and prices), a unit test, and a warning for products never sold.
- Soda: checks on the source run first in Airflow; a failed check stops the pipeline (see "Data quality: Soda checks and alerts in Airflow" below).
- Airflow: tasks run in order, 2 retries each (0 for the Soda checks, since retrying doesn't fix bad data), one run at a time (DuckDB allows one writer), and an alert written to `logs/airflow_alerts.log` when a task fails for good.
- Code: pytest tests, sqlfluff and pre-commit run on every commit and in GitHub Actions on every pull request (see "CI/CD" below).
- Logging: the dlt pipelines write to `logs/pipeline.log`.


## Pipeline design: ETL (products CSV)
For loading the products CSV (`load_products.py`), the reason why I used ETL, instead of Zero-ETL or ELT, was because I was not planning in any way to use the data which I omitted. So, cleaning the data and having it in my database clean seemed more convenient for me.

## How to run
1. Copy `.env.example` to `.env` and fill in the values
2. `docker compose up -d`
3. `uv sync`
4. `uv run python/load_products.py`

## Cleaning results
59 rows read, 54 loaded: 1 row without an id dropped, 4 duplicates removed,
1 conflicting product_id flagged for review.

## What confused me
- The port 5432 clashed with my Windows PostgreSQL 18, and hence I had to change my port to another port that was not in use.
- Before, I didn't understand why pgAdmin uses `db`, but DBeaver uses `localhost`, but I later
understood that it's because DBeaver is the one that is installed on the PC, while pgAdmin runs inside its own Docker container, so it reaches Postgres by the service name `db`.

## Supplier feed (API extract)

A new file called `fetch_supplier_products.py` was created to help in fetching, and creating the JSON files to keep the data in segments.

I have added a retry function to ensure that if an error code which is retryable happens, instead of crashing it tries again, until it either succeeds or reaches the maximum number of tries. If the error code is not retryable (like 404), it stops straight away.

How to run: `uv run python/fetch_supplier_products.py`

## What I learned in SQL

I used an SQL Lab artifact, which allowed me to learn SQL for Data Engineers. I practiced using window functions like ROW_NUMBER, RANK vs. DENSE_RANK, etc. 

I learned the necessity of using upserts; they are needed in case a person needs to update information in a row, or add new data if it doesn't exist, while ensuring no duplicates are made mistakenly. 

I also learned the usage of indexes. Indexes allow a system to make queries with a lower execution time because, when there is no index, the computer is forced to do a sequential scan, which is a complete scan of the rows present.

## CSV vs Parquet

`compare_formats.py` exports the sales table from Postgres and saves the same data as CSV and as Parquet, then compares file size, read speed and data types.

| Format | Size |
|---|---|
| CSV | 5.54 MB |
| Parquet (snappy) | 1.68 MB (3.3x smaller) |
| Parquet (zstd) | 1.06 MB |

Parquet also kept the column types (like dates), while the CSV came back with dates as plain text. Parquet can also read only the columns I need, which makes it faster.

How to run: `uv run python/compare_formats.py`

## Analytics with DuckDB

`duckdb_analytics.py` uses DuckDB to run SQL directly on the Parquet, CSV and JSON files, without a database server. It joins sales and products, ranks categories by revenue with a window function, reads all the supplier JSON pages at once, and saves a monthly revenue table as a new Parquet file.

I asked the same question (revenue per product) three ways:

| Tool | Time |
|---|---|
| DuckDB on Parquet | 4.8 ms |
| pandas | 14.7 ms |
| Postgres | 25.7 ms |

DuckDB is made for analytics (OLAP), while Postgres is made for an app's day-to-day reads and writes (OLTP), so I'll keep using both for different jobs.

How to run: `uv run python/duckdb_analytics.py` (run `compare_formats.py` first, since it creates the Parquet file)

## Star schema

I designed a star schema for IslandMart's sales: one fact table (fct_orders) and four dimensions (date, product, store and customer, where customer keeps its history with SCD Type 2). See [docs/star_schema.md](docs/star_schema.md).

## ETL vs ELT (same supplier data, loaded twice)

I loaded the same 194 supplier products two ways:
- `python/etl_supplier_products.py`: cleaned in Python with pandas, following the rules in `contracts/supplier_products.yaml`, then loaded only the clean table.
- `python/elt_supplier_products.py`: loaded every product as raw JSON (JSONB) into `raw.supplier_products`, then cleaned it with SQL in `sql/elt_supplier_products.sql`.

Both gave 194 rows, and comparing them with `EXCEPT` found 0 differences.

| | ETL | ELT |
|---|---|---|
| Time (194 rows) | 0.22 s | 0.14 s |
| Where the cleaning lives | Python + data contract | SQL |
| Raw data kept? | No (16 of 27 columns dropped) | Yes, every field |
| Re-clean without calling the API? | No | Yes, rerun the SQL |
| Privacy | Sensitive fields never stored | Everything is stored first |

What I noticed:
- The ELT pipeline looked faster than the ETL, but I have done some research and found that ETL can be faster when one only needs a small part of the data, because less data is moved and stored. With only 194 rows, most of the time here is fixed overhead.

When I'd pick each one:
- ETL when the data has sensitive fields (like phone numbers) that should never be stored, or when I know exactly which columns I need.
- ELT when I want to keep everything and might want to clean it differently later.

How to run: `uv run python/etl_supplier_products.py` and `uv run python/elt_supplier_products.py`

## Incremental loader (watermark)

`python/incremental_supplier_products.py` only loads products whose `updatedAt` is newer than the last successful run. The bookmark (watermark) is saved in the `etl_watermarks` table, and it only moves forward after the load succeeds, in the same transaction. Loading uses upserts, so re-runs and backfills never create duplicates.

The table and the upsert are built from `contracts/supplier_products.yaml`, so adding a column to the contract is enough; the Python code doesn't change.

| Test | Result |
|---|---|
| First run | 194 rows loaded |
| Second run | 0 rows (nothing new) |
| One product changed | 1 row upserted, still 194 rows |
| Backfill from 2026-08-01 | rows reloaded, 0 duplicates, watermark not moved back |

How to run:
- `uv run python/incremental_supplier_products.py`
- `uv run python/incremental_supplier_products.py --since 2026-08-01` (backfill)
- `uv run python/incremental_supplier_products.py --show-sql` (see the SQL built from the contract)

## dlt + dbt (DummyJSON -> DuckDB -> clean views)

For this part, I was learning how to do the ELT work fast and efficiently. It's through using the dbt and dlt libraries, which save data to your database. In this case I was using DuckDB.

I have learned that dlt does the E and L (extraction and loading), while dbt does the transforming and makes your data into clean views. Hence, at the end I used DBeaver to see my cleaned data, without writing Python files to clean the data.

I have learned the importance of using those libraries instead of writing the extraction, loading and transformation Python files myself. They do them automatically by themselves, and as the programmer, all I am left with is deciding the configuration and where the data goes. Without forgetting that I write the SQL files as well, but the remaining tasks are done by those libraries.

Even though I had one source and a few tables, I learned that dbt and dlt are mostly useful when one is working on very big projects, like fetching data from many sources and having thousands of tables.

How to run:
- `uv run python/dlt_dummyjson.py`
- `cd islandmart_dbt` then `dbt build`

## Star schema in dbt (staging -> intermediate -> marts)

Previously, I had created a Lucidchart diagram showing the star schema, which is one of the most efficient and easy ways for data users (e.g. data analysts and scientists) to query transformed data.

Hence, I have now implemented the star schema in dbt, and I have learned that for ELT pipelines, the best way to implement dbt is following a certain pattern, which is staging, to intermediate, and lastly marts (the star schema in my database).

### Where the data comes from
- `sql/01_setup_customers.sql` adds 500 customers (Mauritian towns and districts) to Postgres and links every sale to a customer and a store.
- `python/dlt_islandmart_postgres.py` loads products and sales from Postgres into DuckDB (`raw_islandmart`) with dlt: products are replaced, sales are loaded incrementally on `sale_id` and appended. In v2 it also loads orders and inventory (see "New sources and order events (v2)"). Customers used to be loaded raw here (incrementally on `updated_at` and merged); since v2 they are never loaded raw, and come masked from silver instead (see "dbt reads v2"). `--refresh` rebuilds everything from scratch.
- Seeds: `stores.csv` (5 stores) and `mauritius_public_holidays_2026.csv`.

### Layers
| Layer | Models | What it does |
|---|---|---|
| Staging | `stg_islandmart__products`, `stg_islandmart__sales`, `stg_islandmart__customers` | This part is in charge of the general clean-up, like fixing data types, renaming columns, removing the duplicate product, and removing or hashing personal data. |
| Snapshot | `customers_snapshot` | This allows the company not to lose important information when, for instance, a client's data changes (e.g. location). A new row is added only when the client's details change, and the old rows are kept as history, to be used when needed. |
| Intermediate | `int_sales_with_customer_versions` | Here is where some business logic starts to come in, e.g. matching sales with their customers. |
| Marts | `fct_orders`, `dim_date`, `dim_product`, `dim_customer`, `dim_store` | This is the last part, which organises the data into dimensions and a fact table to make querying the data easier. |

Grain of `fct_orders`: one row per product line in a sale.

### SCD Type 2 (customer history)
While building the star schema in dbt, I wanted to see what happens when a client changes location. Because I had added snapshots, both the data before and after relocating were kept: customer 42's sales before 1 June 2026 still count under Curepipe, and the ones after count under Grand Baie.

### Tests
- Generic tests: `unique`, `not_null`, `accepted_values`, `relationships` (every key in `fct_orders` exists in its dimension).
- Singular tests: amount = quantity x price, and exactly one current version per customer.
- Unit test: staging keeps the most recently updated row when a product appears twice.
- Privacy test: `assert_no_pii_in_models` fails if any table dbt builds has a column named `email`, `phone`, `first_name`, `last_name` or `address`.

The reason tests were added to this project is to make it easy to catch mistakes, so a data engineer can see when the rules they set are broken much faster, before bad data reaches the marts.

### How to run
1. `docker compose up -d`
2. Run `sql/00_setup_sales.sql`, then `sql/01_setup_customers.sql` in Postgres
3. `uv run python/dlt_islandmart_postgres.py`
4. `cd islandmart_dbt`, then `dbt seed` and `dbt build`
5. `dbt docs generate` and `dbt docs serve` to see the lineage

## Data model

Below, I have represented what the star schema looks like. This is done to help the users of the data, like analysts, to query it more easily and faster.

```mermaid
erDiagram
    DIM_DATE ||--o{ FCT_ORDERS : "date_key"
    DIM_PRODUCT ||--o{ FCT_ORDERS : "product_key"
    DIM_STORE ||--o{ FCT_ORDERS : "store_key"
    DIM_CUSTOMER ||--o{ FCT_ORDERS : "customer_key"
    DIM_DATE ||--o{ FCT_ORDER_EVENTS : "date_key"
    DIM_STORE ||--o{ FCT_ORDER_EVENTS : "store_key"
    DIM_STORE ||--o{ ORDER_STATUS_CURRENT : "store_key"
    FCT_ORDERS ||--o{ MART_DAILY_REVENUE : "sum per day and store"
    FCT_ORDER_EVENTS ||--o{ ORDER_STATUS_CURRENT : "latest event per order"

    FCT_ORDERS {
        BIGINT sale_id PK "degenerate dimension"
        INT date_key FK
        INT product_key FK
        INT store_key FK
        VARCHAR customer_key FK "customer version on the sale date"
        INT quantity
        NUMERIC unit_price_mur
        NUMERIC sales_amount_mur
    }
    DIM_DATE {
        INT date_key PK "e.g. 20261104"
        DATE full_date
        VARCHAR day_name
        VARCHAR month_name
        BOOLEAN is_weekend
        BOOLEAN is_public_holiday "from the Mauritius holidays seed"
    }
    DIM_PRODUCT {
        INT product_key PK
        VARCHAR product_name
        VARCHAR category
        NUMERIC price_mur
    }
    DIM_STORE {
        INT store_key PK
        VARCHAR store_name
        VARCHAR town
        VARCHAR district
    }
    DIM_CUSTOMER {
        VARCHAR customer_key PK "one per version (SCD2)"
        INT customer_id
        VARCHAR email_hash
        VARCHAR town
        VARCHAR district
        VARCHAR loyalty_tier
        TIMESTAMP valid_from
        TIMESTAMP valid_to
        BOOLEAN is_current
    }
    FCT_ORDER_EVENTS {
        VARCHAR event_id PK
        BIGINT order_id
        BIGINT customer_id
        INT store_key FK
        INT date_key FK
        VARCHAR stage
        TIMESTAMPTZ event_time
    }
    ORDER_STATUS_CURRENT {
        BIGINT order_id PK
        BIGINT store_key FK
        VARCHAR current_status
        TIMESTAMPTZ status_since
        BOOLEAN is_stuck
    }
    MART_DAILY_REVENUE {
        INT date_key
        BIGINT store_key
        BIGINT sales_lines
        HUGEINT units_sold
        DECIMAL revenue_mur
    }
    PRODUCT_QUALITY_FLAGS {
        BIGINT product_id PK "catalogue product"
        BIGINT breakage_reports
        BIGINT not_as_described_reports
        BOOLEAN show_breakage_warning
    }
```

- **Grain of `fct_orders`:** one row per product line in a sale.
- **v2 gold marts:** `fct_order_events` (one row per order event), `order_status_current` (one row per order), `mart_daily_revenue` (one row per day and store) and `product_quality_flags` (one row per catalogue product, from the DummyJSON reviews, so it has no link to `dim_product`).
- **Keys:** products, stores and dates use their own IDs as keys. Customers use a surrogate key (one per version), because a customer can have several versions.
- **Incremental:** `fct_orders` only adds sales with a `sale_id` higher than the last one loaded, so a daily run doesn't rebuild 200,000+ rows.
- **Macro:** `date_key()` builds the date key the same way in `dim_date` and `fct_orders`.

### NB
- Inside the `fct_orders` table, I used an incremental model, but not in my dimension tables. This is because the fact table is big and keeps growing, since new sales are added constantly, while the dimension tables are small and quick to rebuild. Changes in customers' details are handled by the snapshot instead.

  Hence, to minimise the processing time, the incremental model only loads information that hadn't been loaded before.

- Another important change I added is the macro for `date_key`. The reason is to avoid rewriting the same code that turns dates into numbers.

## Orchestration: Airflow vs Dagster

I scheduled the same IslandMart pipeline with both tools:
- Airflow: `airflow/dags/islandmart_elt_daily.py` runs the dlt and dbt pipeline daily in Docker (official docker-compose, Airflow 3.3.2).
- Dagster: `python/dagster_defs.py` runs dlt and dbt as assets (`dagster-dlt` + `dagster-dbt`).

What I noticed:
1. Running Dagster was faster than Airflow, and the reason is that Dagster is lighter compared to Airflow. In my setup, it doesn't need Docker; it runs locally on my PC, and it runs the dlt and dbt work automatically, because it reads my dlt source and dbt project by itself.
2. I also learned that Airflow is better as a scheduler of anything, beyond dealing with data, while Dagster is designed mainly for data.
3. I also learned that Airflow doesn't run directly on Windows, so I ran it with Docker, while Dagster ran straight from my project.

In conclusion, I'd go with Dagster if all I wanted to schedule/automate were data jobs, but use Airflow when I want to be able to schedule other things too.

How to run:
- Airflow: `cd airflow`, `docker compose up -d`, then trigger `islandmart_elt_daily` at http://localhost:8080
- Dagster: `uv run dagster dev -f python/dagster_defs.py`, then open http://localhost:3000

## Mini-project 1: end-to-end ELT pipeline

At the end, I was able to finish my first data engineering project with IslandMart DB, which fetches data saved in Postgres and from the DummyJSON API, and uses Airflow to automate the whole pipeline. That is, Airflow is the scheduler I have added, so that the extraction, loading and transformation (staging, intermediate and marts) are done automatically at a set time, and the dashboard (Streamlit) always shows the fresh data.

It's also important to note that I set it up in a way that if an error happens (i.e. a process fails), the task is retried twice, and if it still fails, the next steps don't run. Instead, it reports which task failed, and the specific error can be found in that task's log.

Below are the processes that are now happening automatically:

    Airflow DAG islandmart_elt_daily (daily)
      soda_source_checks -> load_dummyjson_api -> load_postgres_to_duckdb -> dbt_build -> dbt_test
      Streamlit dashboard reads the marts from warehouse/islandmart.duckdb

- `airflow/dags/islandmart_elt_daily.py`: 5 tasks in order (the Soda checks were added first later), 2 retries each (0 for the Soda checks), and an alert when a task fails for good (written to the task log and `logs/airflow_alerts.log`).
- `airflow/Dockerfile` + `airflow/requirements.txt`: Airflow runs from a custom Docker image with dlt and dbt pre-installed, instead of installing packages at every start.
- `python/dashboard.py`: Streamlit dashboard with revenue, revenue per month, revenue by district, holidays vs normal days, and the top 10 products.

How to run:
1. `docker compose up -d` (IslandMart Postgres)
2. `cd airflow`, `docker compose build` (first time only), `docker compose up -d`, then trigger `islandmart_elt_daily` at http://localhost:8080
3. `uv run streamlit run python/dashboard.py`, then open http://localhost:8501

## Cloud storage (Azure) and Data Factory

The same pipeline can now load into a data lake instead of the local DuckDB file. Nothing in the source code changes. Only the destination does.

```bash
uv run python python/dlt_islandmart_postgres.py                     # Postgres -> local DuckDB (default)
uv run python python/dlt_islandmart_postgres.py --destination lake  # Postgres -> Parquet in Azure storage
uv run python python/query_lake.py                                  # DuckDB reads the Parquet straight from storage
```

Locally the lake is **Azurite** (Microsoft's storage emulator in Docker). In the cloud it is **ADLS Gen2**, created with Terraform in `terraform/azure` (resource group, storage account with bronze/silver/gold containers, lifecycle rule, and an Azure Data Factory with permission to the storage through its managed identity, no keys).

### Local to cloud mapping

| Part | Local | Cloud (Azure) |
|---|---|---|
| Object storage | Azurite (Docker, port 10000) | ADLS Gen2 storage account |
| Containers | bronze / silver / gold | bronze / silver / gold |
| Load raw data to the lake | dlt filesystem destination (`az://bronze/islandmart`) | same code, same URL |
| Query the lake | DuckDB `azure` extension | same code, same query |
| Credentials | Azurite's public dev connection string in `.env` | account name + key set in the terminal session only |
| Infrastructure | `docker compose` / Terraform Docker provider | Terraform `azurerm` provider |
| Copy between layers | — | Azure Data Factory pipeline (`adf/pl_copy_bronze_to_silver.json`) |

![IslandMart raw tables in ADLS Gen2](docs/images/adls_bronze_islandmart.png)

### Azure Data Factory practice pipeline

`pl_copy_bronze_to_silver` copies the IslandMart Parquet files from `bronze/islandmart` to `silver/islandmart` with a Copy data activity (binary copy, so files are moved byte for byte). It is a practice pipeline to learn Data Factory: it copies, it does not transform.

![Data Factory pipeline](docs/images/adf_pipeline.png)
![Data Factory run succeeded](docs/images/adf_run_succeeded.png)


### Local lake with Terraform (v2)

Docker Compose runs the app database (Postgres and pgAdmin); Terraform runs the lake. Each container has one owner, so the two tools never fight over it.

- `terraform/local` creates a Docker network (`islandmart-net`), a volume (`islandmart_lake`) and the Azurite container (`islandmart-azurite`, port 10000, the same address as in `.env`).
- `python/create_lake_containers.py` creates the bronze, silver and gold containers inside it, and is safe to run again.
- `make lake-up` does both; `make lake-down` removes them, including the files in the lake (bronze can always be reloaded from the sources).

Bronze holds data exactly as it arrived, silver holds it cleaned and with personal data masked, and gold holds the answers to business questions. IslandRide uses the same Terraform pattern on the same port, so only one Azurite runs at a time.

### New sources and order events (v2)

ELT into bronze: `dlt_islandmart_postgres.py` now loads `orders` (incremental on `updated_at`, merged on `order_id`) and `inventory` (incremental on `updated_at`, merged on `store_id` + `product_id`). A Postgres trigger sets `updated_at` on every update, so an app can never forget and the incremental load never misses a change. Customers go to the DuckDB warehouse but not to the lake: from Day 39, Spark masks their personal data before it lands. `dlt_currency_rates.py` loads daily USD and EUR to MUR rates from the Frankfurter API (incremental on `date`, merged on `date` + `base` + `quote`). In the lake, Parquet files can't be updated in place, so dlt appends; bronze keeps every version and later layers keep the latest.

Order events use the outbox pattern, so an order can never move without its event:
1. `move_orders.py` (playing the shop's app) moves an order one stage forward and writes the event to `order_events_outbox` in the same transaction.
2. `relay_outbox.py` sends waiting events to Redpanda (`order-events`, keyed by `order_id` so each order's events stay in order) and marks them sent only after Redpanda confirms. A crash means an event is sent again, never lost.
3. `consume_order_events.py` writes the events as Parquet into `bronze/islandmart/order_events/event_date=.../`, and moves its Redpanda bookmark only after the file is written.

Run it: `make move`, `make relay`, `make consume`.

Two lessons from building it: a currency bug where both currencies shared one moving watermark (fixed by using the watermark from the start of the run, then backfilled with `--refresh`), and Redpanda advertising `localhost`, which on Windows resolved to IPv6 and failed (fixed by advertising `127.0.0.1`).

### Pipelines 2 and 3 (v2): customers ETL, order events in silver, live stock

**Pipeline 2, ETL (customers).** `python/etl_customers_silver.py` reads customers from the live Postgres (DuckDB attaches it read-only), hashes the email with `sha256(salt + lower(trim(email)))`, drops first name, last name, phone and address, trims the text columns, keeps the newest row per customer, and only then writes `silver/islandmart/customers/customers.parquet`. A gate stops everything if any output column is personal data. Raw personal data never lands in the lake, which closes v1's gap (v1 hashed emails in dbt, after the raw table had already landed).

I used DuckDB instead of Spark here: I had already shown Spark in IslandRide on 5.3 million rows, and for 500 customers DuckDB is the right size. It also runs the same `sha256` as my dbt macro, so the same customer gets the same hash in v1 and v2. `python/check_silver_customers.py` proves it: 500 customers, 500 identical hashes.

**Order events, bronze to silver.** `python/silver_order_events.py` reads the events straight from bronze, keeps one row per `event_id` (the relay and the consumer can deliver an event twice, never zero times), fixes the types, drops unknown stages, and writes one file per day (in UTC) to `silver/islandmart/order_events/`.

**Pipeline 3, Zero-ETL (stock per store).** `python/zero_etl_stock.py` answers "which products will run out soon, in which store?" by joining the live `inventory` table in Postgres with the sales history in the lake, inside DuckDB, with nothing copied. It lists the products with less than 7 days of stock at the last 30 days' selling speed. Known issue: product 41 is used by two products in the source, so its selling speed looks doubled; Soda already fails on this every morning, and the fix belongs in the shop's data.

Run them: `make etl-customers`, `make silver-events`, `make stock`.

**Lessons from building it:**
- A space after `PII_SALT=` in `.env` gave dbt and Python two different salts, so every hash differed. Python's dotenv strips spaces; the value dbt received didn't. Fixed by cleaning `.env`, then re-hashing the stored snapshot rows from the raw emails (`python/rehash_customer_history.py`), keeping every history row instead of rebuilding.
- dbt doesn't read `.env` by itself, so the Makefile now runs `uv run --env-file ../.env dbt ...`. uv's stricter parser then failed on a Windows path with backslashes, so paths in `.env` use forward slashes.
- Incremental models never revisit old rows: after the customer history changed, 199 old sales still pointed to a deleted version. `dbt build --select fct_orders+ --full-refresh` rebuilt them.
- Turning a timestamp into a date depends on the time zone (23:59 UTC is already the next day in Mauritius), so silver's daily files are always cut in UTC.

### dbt reads v2: new staging models and masked customers

`python/load_silver_to_warehouse.py` copies the lake's silver tables into the warehouse's `silver` schema (replacing them each run), so dbt reads them as normal sources. I copy instead of reading the lake directly from dbt, because it works the same in dbt Fusion and later inside Airflow's container; the copy only ever holds masked data.

New staging models, each with tests:
- `stg_silver__customers` (masked) and `stg_silver__order_events` (one row per event; every event's order must exist).
- `stg_islandmart__orders`, `stg_islandmart__inventory` and `stg_currency__rates`, from the warehouse's raw tables, which dlt already merged. Two singular tests check keys made of several columns (store + product, date + currency pair).

`dim_customer` is now built from masked data only: the customer snapshot reads `stg_silver__customers` instead of the raw table. Because the hashes were already identical (500 of 500), the switch created no fake versions: still 500 rows for 500 customers. Then raw customers were removed from the warehouse completely: dlt no longer loads them, the v1 staging model is gone, and the raw tables were dropped. The shop's app database keeps every customer; analytics knows them only by ID and hash. `python/check_silver_customers.py` checks all of it: 500/500 hashes, 500 snapshot rows, 0 raw customer tables.

Run it: `make etl-customers`, `make load-silver`, then `make dbt`.

### Gold marts (v2)

Four business-ready tables on top of the star schema:
- `fct_order_events`: one row per order event. It is incremental: each run reads only events at or after the newest one already loaded, and `delete+insert` on `event_id` makes that overlap safe, so a re-run creates no duplicates.
- `order_status_current`: where every order is now, and `is_stuck` if it is not delivered and has stayed in the same stage longer than `stuck_after_hours` (a dbt var, default 24).
- `product_quality_flags`: counts of breakage, "not as described" and poor-quality reviews per product. A warning shows when breakage reports go over `breakage_warning_threshold` (default 5).
- `mart_daily_revenue`: revenue per day per store. A test checks that its total equals `fct_orders`.

**Limits of the sample data:** the synthetic orders never moved, so every undelivered order shows as stuck. The DummyJSON reviews have no breakage comments and no dates, so no breakage warning fires, and the 30-day window can't be applied yet.

### Contracts and the size data contract (v2)

- **Model contracts:** every gold mart (`fct_order_events`, `order_status_current`, `product_quality_flags`, `mart_daily_revenue`) has `contract: enforced: true`, so dbt checks the column names and types before building. If someone renames a column or changes its type, the build fails before a dashboard breaks.
- **Size data contract:** `stg_dummyjson__products` now has `width_cm`, `height_cm` and `depth_cm`, with `not_null` tests and `assert_every_product_has_a_size` (no size of 0 or below). A product without a real size fails the build, so buyers can always check it fits.
- `fct_order_events` uses `on_schema_change: append_new_columns`, because dbt Fusion compares type spellings (`BIGINT` vs `bigint`) and would otherwise stop every incremental run; the contract still checks the types.
- `dbt docs generate` then `dbt docs serve` (with `uv run --env-file ../.env`) shows every model, its columns and the lineage graph.

### Live order tracker (v2)

`python/track_orders_live.py` (`make track`) is a second reader on the `order-events` topic, with its own consumer group (`order-tracker`), so it never moves the bronze writer's position. It keeps `order_tracker` in Postgres: one row per order with its latest stage, which the shop app can read straight away, within seconds of a move instead of the next day.

- **Watermark:** the consumer group's committed offset. It is committed only after Postgres has saved the batch, so a crash means the batch is read again, never lost.
- **Idempotency:** an upsert on `order_id` that only updates when the new event is newer (`WHERE order_tracker.stage_since < EXCLUDED.stage_since`), so replayed or late events change nothing.
- **Stuck orders:** once a minute, orders not delivered and at one stage longer than `--stuck-hours` (default 24) go into `stuck_order_alerts`. Its key is (order_id, stage), so each order is alerted once per stage, not every minute.
- **Broken messages** are skipped, so one bad event can't crash the tracker again on every restart.
- Tables: `sql/04_setup_order_tracker.sql`. Tests: `tests/test_track_orders_live.py`.

I chose a Python consumer instead of Spark Structured Streaming because it is light on a laptop already running Redpanda and Docker, and Spark was already shown in IslandRide.

## Zero-ETL: live inventory with DuckDB federation

`python/zero_etl_inventory.py` attaches the live IslandMart Postgres to DuckDB (read-only) and joins it with the lake's `fct_orders.parquet` in one query, with no copy pipeline. It answers: "For our best-selling products, how much stock do we have right now?"

- **Proof it's live:** I changed Chilli Paste Jar's stock in Postgres from 0 to 500 and re-ran the query; it showed 500 immediately, with no dlt, dbt or Airflow run. The lake's units sold did not change, because the lake is a copy.
- **Finding 1:** Chilli Paste Jar is a top seller (12,085 units) with 0 in stock, a question that needs current data.
- **Finding 2:** `product_id` 41 belongs to two products (Carrots and Potatoes), so the join fans out and both show the same 23,380 units. Federation reads the raw source, so it skips my dbt cleaning; a uniqueness test on `product_id` would catch it.

**Trade-offs:** federation is always current and needs no pipeline, but every query adds load to the app database, keeps no history, and depends on the database being up. CDC (for example Debezium into Kafka) reads the database's change log instead, so the app is read once per change and a copy stays a few seconds behind.


## Data quality: Soda checks and alerts in Airflow

`soda/checks/islandmart.yml` checks the live IslandMart Postgres (the source) before anything is loaded. `python/run_soda.py` runs the checks, writes warnings to `logs/airflow_alerts.log`, and exits with an error if any check fails. In Airflow, `soda_source_checks` is the first task of `islandmart_elt_daily`.

| Dimension | Check | On failure |
|---|---|---|
| Volume | `row_count > 0` on products and sales | fail |
| Uniqueness | `duplicate_count(product_id) = 0` on products | **fail: stop the pipeline** |
| Completeness | `missing_count(name) = 0`, `missing_count(product_id) = 0` | fail |
| Completeness | `missing_count(category)` | warn above 0, fail above 5 |
| Validity | price not below 0; quantity at least 1 | fail |
| Consistency | every sale's `product_id` exists in products | fail |
| Freshness | newest `sale_date` within 2 days | **warn: alert and continue** |

**Why these severities:** a duplicate key breaks every join downstream (product 41 is both Carrots and Potatoes), so the pipeline stops until the source is fixed. Old data is still correct, just not recent, so freshness only warns. The Soda task has `retries=0`, because retrying does not fix bad data; retries are for temporary errors like timeouts.

**Result:** the first run failed `soda_source_checks` with 1 failure (the duplicate) and 1 warning (newest sale 40 days old). The load and dbt tasks did not run, and both alerts were written to `logs/airflow_alerts.log`.


## Privacy: PII masking and access control

**Masking in dbt.** `stg_islandmart__customers` drops first name, last name and phone (not needed for analytics) and replaces the email with `email_hash`, built by the `hash_pii` macro: `sha256(salt + lower(trim(email)))`.

- **Why a salt:** a plain MD5 or SHA-256 of an email can be reversed by hashing a leaked list of emails and comparing (a dictionary attack). The secret salt (`PII_SALT`, kept in `.env`, never in the code) makes those guesses useless, while the same customer still always gets the same hash, so counts and joins still work.
- **The salt must not change:** a new salt gives every customer a new hash, so customers would look like new people and their history would split.
- **History had to be fixed too:** the customer snapshot only adds rows when `updated_at` changes, so it still held the old MD5 hashes and passed them to `dim_customer`. I rebuilt the snapshot so every stored hash is the new one. In a real system, the history would be re-hashed from the raw data instead, so it is not lost.

**Access control.** Because this pipeline was ELT, the raw tables in the warehouse held real emails, names and phones (in v2 they are gone, see "dbt reads v2"). DuckDB is a single file with no user accounts, so access is controlled by file:

| File | Contents | Who uses it |
|---|---|---|
| `warehouse/islandmart.duckdb` | everything (in v1 this included the raw tables with PII) | the pipeline only (dlt, dbt, Airflow) |
| `warehouse/islandmart_analytics.duckdb` | only the approved marts, with hashed emails | analysts and dashboards |

`python/publish_analytics.py` copies only an approved list of tables (deny by default), checks that no column is named `email`, `phone`, `first_name` or `last_name`, and only then replaces the analysts' file. Reading `raw_islandmart.customers` from the analysts' file fails because the table does not exist there. In Postgres, Snowflake or BigQuery, the same rule would be enforced with roles and `GRANT SELECT` on the marts only.

## CI/CD: tests, linting and pre-commit

Every change is checked automatically, so nothing that breaks the pipeline or leaks a secret reaches `main`:

- pytest tests in `tests/` use fake data and fake services (a fake warehouse, a fake embedder, a fake storage client, fake Kafka and database objects), so they run in seconds with no database, lake or broker.
- sqlfluff lints all the dbt SQL (`islandmart_dbt/.sqlfluff`).
- pre-commit runs on every commit: a guard that blocks `.env`, databases, logs and Terraform state, a private key check, sqlfluff and pytest. `make setup` installs it.
- GitHub Actions (`.github/workflows/ci.yml`) runs the same pre-commit checks on every pull request, so skipping them locally doesn't help.

Real data is checked separately, every day in Airflow, by Soda (the source) and dbt tests (the models), because CI never sees the real data.

## AI-ready data: semantic search with pgvector

Keyword search (`LIKE '%eyelash%'`) only finds products that contain the same words. Semantic search finds products with the same meaning: "something to make my eyelashes longer" returns the Essence Mascara, even though they share almost no words.

How it works:
1. `stg_dummyjson__products` keeps the product description (trimmed, with a `not_null` test), so only clean text is embedded.
2. `python/embed_products.py` turns each product's title and description into 384 numbers (an embedding) with a free local model (`all-MiniLM-L6-v2`, sentence-transformers), and stores them in Postgres with the pgvector extension (`product_embeddings` table).
   - Incremental: the watermark is the newest `updated_at` already embedded with this model, so later runs only embed new or changed products. It uses `>=`, so a product updated at exactly the watermark time is never skipped.
   - Idempotent: an upsert on `product_id` means re-runs update rows instead of duplicating them (first run: 194 products, second run: 1).
   - If the model changes, there is no watermark for the new model yet, so every product is re-embedded.
3. `python/search_products.py` embeds the question with the same model and returns the 5 closest products, using pgvector's cosine distance (`<=>`).

Examples:
- "I want to smell nice": 5 perfumes, with no title containing "smell"
- "something to keep my phone charged on a trip": iPhone charger, MagSafe battery pack, wireless charger
- A limit: "Juice" also came up for the phone question, because "juice" is slang for battery power. Real systems combine meaning with filters or keywords (hybrid search).

Run it:
- `uv run --group ai python python/embed_products.py`
- `uv run --group ai python python/search_products.py "your question"`

The model and PyTorch are in a separate `ai` dependency group, so CI stays fast; the tests use a fake embedder and a tiny DuckDB file instead of the real model.
