"""Check monthly updates against a release that holds the right answer: python tests/backtest.py split|api

Both start from the tables as they would have been on August 31, 2026 and add September and October 2026.

split   takes the new records from the October download, in three batches with the dates mixed, because some records
        arrive late. Every table must equal a full load.
api     takes them from USDA's API (needs FDC_API_KEY), and reports what the API leaves out.

Needs the October download and a finished full load with no later updates in it. Works in data/backtest.
"""
import csv
import gzip
import json
import os
import shutil
import subprocess
import sys
import zipfile
from datetime import date
from io import TextIOWrapper
from pathlib import Path

import duckdb

REAL = Path("data")
WORK = REAL / "backtest"
START, RELEASE = "2026-08-31", "2026-10-29"
BATCHES = ["2026-09-25", "2026-10-10", RELEASE]
TABLES = {"ingredient_versions": "barcode, version", "ingredient_changes": "barcode, version", "products": "barcode",
          "nutrition": "barcode", "health": "barcode", "swaps": "barcode"}


def base() -> None:
    """The two Delta tables as of START."""
    from pyspark.sql import functions as F

    from ingredient_tracker import records, updates
    from ingredient_tracker.spark import get_spark
    updates.FOLDER = WORK / "none"
    spark = get_spark()
    bronze = spark.read.parquet(str(REAL / "bronze")).where(F.col("available_date") <= START)
    print(f"start: {records.load_all(spark, WORK / 'silver', bronze, REAL / 'raw' / f'{RELEASE}.zip', REAL / 'raw' / RELEASE / 'branded_food.csv'):,} records")


def from_download() -> list[dict]:
    """The records after START, in the API's format."""
    from ingredient_tracker.nutrition import NUTRIENTS
    from ingredient_tracker.updates import NAMES
    folder = REAL / "raw" / RELEASE
    con = duckdb.connect()
    source = lambda f: f"read_csv('{folder / f}', header=true, all_varchar=true, quote='\"', escape='\"')"
    found = con.sql(f"select b.*, f.description as product_name from {source('branded_food.csv')} b left join {source('food.csv')} f using (fdc_id) "
                    f"where available_date > '{START}'")
    foods = {}
    for values in found.fetchall():
        r = dict(zip(found.columns, values))
        foods[r["fdc_id"]] = {theirs: r[ours] for ours, theirs in NAMES.items()} | {
            "fdcId": int(r["fdc_id"]), "tradeChannels": json.loads(r["trade_channel"]) if r["trade_channel"] else None, "foodNutrients": []}
    with zipfile.ZipFile(folder.with_suffix(".zip")) as z:
        name = next(n for n in z.namelist() if n.endswith("/food_nutrient.csv") or n == "food_nutrient.csv")
        rows = csv.reader(TextIOWrapper(z.open(name), encoding="utf-8"))
        at = {c: i for i, c in enumerate(next(rows))}
        i, n, a = at["fdc_id"], at["nutrient_id"], at["amount"]
        for r in rows:
            if r[i] in foods and r[a] != "" and int(r[n]) in NUTRIENTS:
                foods[r[i]]["foodNutrients"].append({"nutrientId": int(r[n]), "value": float(r[a])})
    return list(foods.values())


def save(foods: list[dict], batches: list[str]) -> None:
    (WORK / "updates").mkdir()
    for i, day in enumerate(batches):
        part = [f for f in foods if f["fdcId"] % len(batches) == i]
        (WORK / "updates" / f"{day}.json.gz").write_bytes(gzip.compress(json.dumps(part).encode()))
        print(f"batch {day}: {len(part):,} records")


def merge(days: list[str]) -> None:
    from ingredient_tracker import records, updates
    from ingredient_tracker.spark import get_spark
    updates.FOLDER = WORK / "updates"
    for day in days:
        print(f"merged {day}: %d new, %d changed" % records.add_new(get_spark(), WORK / "silver", [day]))


def steps(*names: str) -> None:
    for name in names:
        subprocess.run([sys.executable, "-m", "ingredient_tracker", name], env=os.environ | {"DATA_DIR": str(WORK)}, check=True)


def compare() -> dict[str, tuple[int, int, int]]:
    """Rows in a full load, rows only there, and rows only in the updated tables."""
    out = {}
    for t in TABLES:
        full, ours = (f"select * from read_parquet('{root}/silver/{t}/*.parquet')" for root in (REAL, WORK))
        count = lambda q: duckdb.sql(f"select count(*) from ({q})").fetchall()[0][0]
        out[t] = count(full), count(f"{full} except all {ours}"), count(f"{ours} except all {full}")
        print(f"{t:<22} {out[t][0]:>9,} rows, {out[t][1]:>6,} only in the full load, {out[t][2]:>6,} only after updates")
    return out


def main(how: str) -> None:
    if (REAL / "updates").exists():
        sys.exit("data/updates holds later records, so data/silver is not the right answer for this check")
    for folder in ("silver", "updates"):
        shutil.rmtree(WORK / folder, ignore_errors=True)
    if not (WORK / "base").exists():  # Both checks can use it. Delete data/backtest to make it again.
        base()
        steps("history", "changes")  # so that the update has earlier results to reuse
        (WORK / "silver").rename(WORK / "base")
    shutil.copytree(WORK / "base", WORK / "silver")
    if how == "split":
        save(from_download(), BATCHES)
        merge(BATCHES)
    else:
        from ingredient_tracker.updates import published
        save(published(date(2026, 9, 1), date.fromisoformat(RELEASE)), [RELEASE])
        merge([RELEASE])
    steps("history", "changes", "nutrition", "health", "swaps")
    different = [t for t, (_, missing, extra) in compare().items() if missing or extra]
    if how == "split":
        sys.exit(f"these tables differ: {', '.join(different)}" if different else None)


if __name__ == "__main__":
    main(sys.argv[1])
