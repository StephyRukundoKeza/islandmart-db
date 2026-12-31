"""One-time fix: re-hash the emails stored in customers_snapshot with the current PII_SALT, keeping every history row."""
import os

import duckdb
from dotenv import load_dotenv

load_dotenv()

REHASH_SQL = """
UPDATE main.customers_snapshot AS s
SET email_hash = sha256(concat($salt, lower(trim(r.email))))
FROM raw_islandmart.customers AS r
WHERE r.customer_id = s.customer_id
"""

if __name__ == "__main__":
    con = duckdb.connect("warehouse/islandmart.duckdb")
    con.execute(REHASH_SQL, {"salt": os.environ["PII_SALT"]})
    print("Re-hashed rows:", con.execute("SELECT count(*) FROM main.customers_snapshot").fetchone()[0])