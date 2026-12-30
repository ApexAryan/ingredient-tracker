"""Command line: python -m ingredient_tracker {download,bronze,history,report,all}"""
import argparse
import subprocess
import sys
import time

from pyspark.sql import functions as F

from . import config, download, history
from .bronze import build_bronze
from .spark import get_spark


def run_download():
    for r in config.RELEASES:
        download.unpack(download.fetch(r))
        print(f"{r}: ready")


def run_bronze():
    for r in config.RELEASES:
        folder = config.RAW / r
        rows = build_bronze(get_spark(), folder / "branded_food.csv", folder / "food.csv", r, config.BRONZE)
        print(f"{r}: {rows:,} rows")


def run_history():
    spark = get_spark()
    records_path, versions_path = str(config.SILVER / "records"), str(config.SILVER / "ingredient_versions")
    # Read the releases by name so a leftover folder can never slip in.
    bronze = spark.read.option("basePath", str(config.BRONZE)).parquet(
        *[str(config.BRONZE / f"release_date={r}") for r in config.RELEASES])
    history.us_only(history.clean_records(bronze)).write.mode("overwrite").parquet(records_path)
    records = spark.read.parquet(records_path)
    history.ingredient_versions(records).write.mode("overwrite").parquet(versions_path)
    versions = spark.read.parquet(versions_path)
    history.products(records, versions).write.mode("overwrite").parquet(str(config.SILVER / "products"))
    check(spark)


def check(spark):
    """Fail loudly if the tables break a rule everything later depends on."""
    p = spark.read.parquet(str(config.SILVER / "products"))
    v = spark.read.parquet(str(config.SILVER / "ingredient_versions"))
    current = v.where("is_current").groupBy("barcode").count()
    problems = {
        "duplicate products": p.count() - p.select("barcode").distinct().count(),
        "products with more than one current list": current.where("count > 1").count(),
        "versions without a product": v.join(p, "barcode", "left_anti").count(),
        "periods that end before they start": v.where("last_seen < first_seen or replaced_on < last_seen").count(),
    }
    bad = {k: n for k, n in problems.items() if n}
    if bad:
        raise ValueError(f"history checks failed: {bad}")
    print("history checks passed")


def run_report():
    spark = get_spark()
    p = spark.read.parquet(str(config.SILVER / "products")).cache()
    v = spark.read.parquet(str(config.SILVER / "ingredient_versions"))
    print(f"US products:                       {p.count():,}")
    print(f"  with an ingredient list:         {p.where('ingredient_versions > 0').count():,}")
    print(f"  whose ingredient text changed:   {p.where('ingredient_versions > 1').count():,}")
    print(f"  verified in 2024 or later:       {p.where(F.year('last_verified') >= 2024).count():,}")
    print(f"Ingredient versions:               {v.count():,}")
    print(f"Text changes (formatting included): {v.where('version > 1').count():,}")


STEPS = {"download": run_download, "bronze": run_bronze, "history": run_history, "report": run_report}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="ingredient_tracker")
    ap.add_argument("step", choices=[*STEPS, "all"])
    step = ap.parse_args().step
    if step == "all":
        # A fresh process per step, so one step's memory is released before the next begins.
        for name in STEPS:
            if code := subprocess.call([sys.executable, "-m", "ingredient_tracker", name]):
                sys.exit(code)
    else:
        start = time.time()
        STEPS[step]()
        print(f"[{step}] {time.time() - start:.0f}s")
