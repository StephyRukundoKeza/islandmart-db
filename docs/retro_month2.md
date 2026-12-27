# Month 2 retrospective (Days 21-36)

## What I built
- Cloud: loaded IslandMart to Azure Data Lake Storage Gen2 (developed against Azurite) and copied it with an Azure Data Factory pipeline.
- Lakehouse and Spark: a PySpark ETL for IslandRide that quarantines bad rows, keeps the newest record per trip and reloads only one month on backfill; ran it on Databricks with Delta Lake.
- Python and SQL practice: Python Writing Check 10/10, SQL Writing Check 8/8.
- Streaming: ride events through Redpanda (Kafka) and rides per town in 1-minute windows with Spark Structured Streaming.
- Zero-ETL: DuckDB joins the live IslandMart Postgres with Parquet in the lake, with no copy.
- Quality: Soda checks run first in Airflow; a duplicate ID stops the pipeline and old data only warns.
- Privacy and CI/CD: salted email hashing, a separate analysts' database, PII tests, sqlfluff, pre-commit and GitHub Actions.
- AI-ready data: semantic product search with a local model and pgvector, incremental and tested.
- The IslandMart v2 design doc.

## What went well
- Everything I built runs end to end and is documented in the READMEs.
- Tests caught real bugs: the duplicates test failed when I commented out drop_duplicates, the PII test found an email column I added on purpose, and the watermark test fails if I change >= to >.
- I started thinking about design, not just code: I chose access control for analysts, and my design doc starts from real customer problems (wrong sizes, broken items, late deliveries).

## What was hard
- Writing Python from scratch. Reviewing and bug-hunting code works better for me than typing it.
- SQL details: where commas and aliases go, placeholders (?), and table design (every column needs a type).
- Remembering what I built after a pause. When I wrote the v1 summary for the design doc, I couldn't remember the sources, the tools or the order of the Airflow tasks.
- Two long pauses (9 Nov to 3 Dec, and 15 to 27 Dec), so the plan now ends on 10 Jan instead of 29 Dec.
- Windows things: PowerShell quoting, and running a file before saving it.

## What I will do differently in the capstone
- Start each day with a 5-minute recap of what I built the day before, in my own words.
- Write the SQL myself first, even if it's wrong, before asking for the answer.
- Add a test for every new script or model, and break it once to prove it works.
- Keep short daily sessions, even on busy days, instead of long gaps.
- Revise one past project each week, so I can explain it in an interview without notes.
