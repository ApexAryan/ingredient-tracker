"""Check that Snowflake and the local DuckDB file hold the same dbt tables: python -m ingredient_tracker.compare

Every row is turned into text and hashed, and the hashes are added up, so the order of rows does not
matter but any different value does.
"""
import sys

import duckdb

from .config import DATA
from .warehouse import connect

TABLES = ["dim_products", "fct_ingredient_changes", "fct_change_items", "mart_dye_removals", "mart_changes_by_year", "mart_health",
          "mart_swaps", "mart_brand_categories", "mart_brands"]


def as_text(column: str, kind: str) -> str:
    if kind.endswith("[]"):
        text = f"array_to_string({column}, '^')"
    elif kind == "BOOLEAN":
        text = f"case when {column} then 'T' when not {column} then 'F' end"
    elif kind == "DOUBLE":  # one writes 12.0 and the other 12, so give both the same number of decimals
        text = f"cast(cast({column} as decimal(28, 4)) as varchar)"
    else:
        text = f"cast({column} as varchar)"
    return f"coalesce({text}, '~')"


def main() -> None:
    local = duckdb.connect(str(DATA / "warehouse.duckdb"), read_only=True)
    different = []
    with connect() as con, con.cursor() as cur:
        cur.execute("use schema analytics")
        for table in TABLES:
            columns = [(r[0], r[1]) for r in local.sql(f"describe {table}").fetchall()]
            remote_columns = [r[0].lower() for r in cur.execute(f"describe table {table}").fetchall()]
            row = "left(md5(" + " || '|' || ".join(as_text(c, k) for c, k in columns) + "), 8)"
            here = local.sql(f"select count(*), sum(cast('0x' || {row} as bigint)) from {table}").fetchall()[0]
            there = cur.execute(f"select count(*), sum(to_number({row}, 'XXXXXXXX')) from {table}").fetchone()
            same = [int(v) for v in here] == [int(v) for v in there] and [c for c, _ in columns] == remote_columns
            print(f"{table:<24} {int(here[0]):>8,} local {int(there[0]):>8,} Snowflake  {'same' if same else 'DIFFERENT'}")
            if not same:
                different.append(table)
    if different:
        sys.exit(f"tables differ: {', '.join(different)}")


if __name__ == "__main__":
    main()
