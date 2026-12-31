"""dlt pipeline: daily USD and EUR to MUR exchange rates from the Frankfurter API -> DuckDB or the lake (bronze)."""
import argparse
import os
from pathlib import Path

import dlt
from dlt.sources.helpers import requests
from dotenv import load_dotenv

load_dotenv()
DUCKDB_PATH = os.getenv("DUCKDB_PATH", "warehouse/islandmart.duckdb")
API_URL = "https://api.frankfurter.dev/v2/rates"
BASES = ["USD", "EUR"]
FIRST_DAY = "2026-01-01"


def fetch_rates(base, since, get=requests.get):
    """Rates from `base` to MUR for every day from `since` to today, as a list of {date, base, quote, rate}."""
    response = get(API_URL, params={"base": base, "quotes": "MUR", "from": since}, timeout=30)
    response.raise_for_status()
    return response.json()


@dlt.resource(name="currency_rates", primary_key=["date", "base", "quote"], write_disposition="merge")
def currency_rates(day=dlt.sources.incremental("date", initial_value=FIRST_DAY)):
    since = day.start_value  # the watermark when this run started; last_value moves as rows arrive
    for base in BASES:
        yield fetch_rates(base, since)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", choices=["duckdb", "lake"], default="duckdb")
    parser.add_argument(
        "--refresh", action="store_true",
        help="Drop the rates table and its watermark, then reload everything from FIRST_DAY",
    )
    args = parser.parse_args()

    if args.destination == "lake":
        destination, pipeline_name, file_format = dlt.destinations.filesystem(), "currency_rates_lake", "parquet"
    else:
        Path(DUCKDB_PATH).parent.mkdir(parents=True, exist_ok=True)
        destination, pipeline_name, file_format = dlt.destinations.duckdb(DUCKDB_PATH), "currency_rates", None

    pipeline = dlt.pipeline(pipeline_name=pipeline_name, destination=destination, dataset_name="raw_currency")
    print(pipeline.run(currency_rates(), loader_file_format=file_format, refresh="drop_sources" if args.refresh else None))
    normalize = pipeline.last_trace.last_normalize_info
    print("Rows loaded:", normalize.row_counts if normalize else {})
