import pathlib

import duckdb

WAREHOUSE = "warehouse/islandmart.duckdb"
OUT_DIR = pathlib.Path("data/export")


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(WAREHOUSE, read_only=True)

    tables = con.sql("""
        SELECT table_schema, table_name
        FROM information_schema.tables
        WHERE table_name LIKE 'fct_%' OR table_name LIKE 'dim_%'
    """).fetchall()

    for schema, name in tables:
        target = (OUT_DIR / f"{name}.parquet").as_posix()
        con.sql(f"COPY \"{schema}\".\"{name}\" TO '{target}' (FORMAT parquet)")
        print(f"exported {schema}.{name} -> {target}")

    con.close()


if __name__ == "__main__":
    main()