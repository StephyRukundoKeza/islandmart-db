    # IslandMart pipeline shortcuts. Run from the project root, e.g. `make all`.
.PHONY: help up down load dbt test docs dashboard airflow-build airflow-up airflow-down all setup embed search lake-up lake-down move relay consume etl-customers silver-events stock load-silver track

help:
	@echo "make up             start the IslandMart Postgres database"
	@echo "make load           load the DummyJSON API and Postgres into DuckDB (dlt)"
	@echo "make dbt            build and test all dbt models"
	@echo "make test           run dbt tests only"
	@echo "make docs           generate and open the dbt docs"
	@echo "make dashboard      open the Streamlit dashboard"
	@echo "make airflow-build  build the custom Airflow image"
	@echo "make airflow-up     start Airflow (http://localhost:8080)"
	@echo "make airflow-down   stop Airflow"
	@echo "make all            start Postgres, load, then build with dbt"
	@echo "make setup          install dependencies and the pre-commit checks (run once)"
	@echo "make embed          embed new or changed product descriptions into pgvector"
	@echo "make search Q=\"...\" semantic search over products"
	@echo "make lake-up        create the local lake (Terraform: Azurite) and its bronze/silver/gold containers"
	@echo "make lake-down      remove the local lake, including its files"
	@echo "make move           move 20 orders one stage forward (writes their events to the outbox)"
	@echo "make relay          send waiting order events from the outbox to Redpanda"
	@echo "make consume        write new order events from Redpanda into bronze"
	@echo "make etl-customers  mask customer PII and write clean customers to silver (ETL)"
	@echo "make silver-events  order events bronze -> silver (duplicates removed)"
	@echo "make stock          Zero-ETL: products about to run out, live stock + lake sales"
	@echo "make load-silver    copy the silver tables into the warehouse for dbt"
	@echo "make track          live order tracker: latest stage per order + stuck-order alerts"

up:
	docker compose up -d

down:
	docker compose down

load:
	uv run python/dlt_dummyjson.py
	uv run python/dlt_islandmart_postgres.py

dbt:
	cd islandmart_dbt && uv run --env-file ../.env dbt build

test:
	cd islandmart_dbt && uv run --env-file ../.env dbt test

docs:
	cd islandmart_dbt && dbt docs generate && dbt docs serve

dashboard:
	uv run streamlit run python/dashboard.py

airflow-build:
	cd airflow && docker compose build

airflow-up:
	cd airflow && docker compose up -d

airflow-down:
	cd airflow && docker compose down

all: up load dbt

setup:
	uv sync
	uv run pre-commit install

embed:
	uv run --group ai python python/embed_products.py

search:
	uv run --group ai python python/search_products.py $(Q)

lake-up:
	cd terraform/local && terraform init && terraform apply -auto-approve
	uv run python python/create_lake_containers.py

lake-down:
	cd terraform/local && terraform destroy -auto-approve

move:
	uv run python python/move_orders.py --moves 20

relay:
	uv run python python/relay_outbox.py

consume:
	uv run python python/consume_order_events.py

etl-customers:
	uv run python python/etl_customers_silver.py

silver-events:
	uv run python python/silver_order_events.py

stock:
	uv run python python/zero_etl_stock.py

load-silver:
	uv run python python/load_silver_to_warehouse.py

track:
	uv run python python/track_orders_live.py --follow
