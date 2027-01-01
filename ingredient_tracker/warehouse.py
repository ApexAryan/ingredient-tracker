"""Copy the Parquet tables into Snowflake: python -m ingredient_tracker.warehouse"""
import os
import time

import duckdb
import snowflake.connector

from .config import SILVER

TABLES = {
    "products": """barcode string, product_name string, brand_name string, brand_owner string,
        branded_food_category string, package_weight string, data_source string, latest_fdc_id number,
        label_date date, first_seen date, last_verified date, food_service boolean, records number, ingredient_versions number""",
    "ingredient_versions": """barcode string, version number, ingredients string, first_seen date, last_seen date,
        records number, first_fdc_id number, replaced_on date, is_current boolean""",
    "ingredient_changes": """barcode string, version number, seen_on date, kind string, added array, removed array,
        lost_organic array, old_ingredients string, new_ingredients string, is_real boolean""",
    "nutrition": """barcode string, fdc_id number, status string, kcal double, protein double, carbs double, fat double,
        saturated_fat double, trans_fat double, fiber double, sugar double, added_sugar double, sodium_mg double,
        sugar_alcohol double, serving_size double, serving_unit string, household_serving string,
        package_amount double, package_unit string, as_prepared boolean""",
    "health": """barcode string, grade string, grade_status string, kind string, score double, produce_share double,
        calories_points double, sugar_points double, saturated_fat_points double, salt_points double, sweetener_points double,
        additives_points double, fiber_points double, protein_points double, produce_points double, whole_grain_points double,
        additives array""",
    "swaps": """barcode string, place number, swap_barcode string, closeness number, name_match number,
        ingredient_match number, type_match number, balance_match number""",
}


def connect():
    env = os.environ
    return snowflake.connector.connect(
        account=env["SNOWFLAKE_ACCOUNT"], user=env["SNOWFLAKE_USER"], role=env["SNOWFLAKE_ROLE"],
        warehouse=env["SNOWFLAKE_WAREHOUSE"], database=env["SNOWFLAKE_DATABASE"],
        private_key_file=env["SNOWFLAKE_KEY_FILE"], login_timeout=30,
    )


def load(cur, table: str) -> int:
    """Fill a new table, check its row count, then swap it in. A failed load leaves the old one alone."""
    files = f"{SILVER}/{table}/*.parquet"
    expected = duckdb.sql(f"select count(*) from read_parquet('{files}')").fetchall()[0][0]
    cur.execute(f"create or replace temporary stage load_{table}")
    cur.execute(f"put 'file://{files}' @load_{table} auto_compress = false")
    cur.execute(f"create or replace table {table}_new ({TABLES[table]})")
    cur.execute(f"""copy into {table}_new from @load_{table}
        file_format = (type = parquet use_logical_type = true use_vectorized_scanner = true)
        match_by_column_name = case_insensitive on_error = abort_statement""")
    rows = cur.execute(f"select count(*) from {table}_new").fetchone()[0]
    if rows != expected:
        raise ValueError(f"{table}: Snowflake has {rows:,} rows but the files have {expected:,}")
    cur.execute(f"create table if not exists {table} like {table}_new")
    cur.execute(f"alter table {table}_new swap with {table}")
    cur.execute(f"drop table {table}_new")
    return rows


def main() -> None:
    with connect() as con, con.cursor() as cur:
        cur.execute("create schema if not exists raw")
        cur.execute("use schema raw")
        for table in TABLES:
            start = time.time()
            print(f"{table}: {load(cur, table):,} rows in {time.time() - start:.0f}s", flush=True)


if __name__ == "__main__":
    main()
