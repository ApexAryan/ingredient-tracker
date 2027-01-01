"""Command line: python -m ingredient_tracker {check,download,bronze,records,merge,history,changes,nutrition,health,swaps,report,finish,all,update,sample,final-sample}"""
import argparse
import hashlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

from pyspark.sql import functions as F

from . import config, download, grades, history, nutrition, parser, records, releases, sample, swaps, updates
from .bronze import build_bronze
from .changes import ingredient_changes
from .spark import get_spark


NOTHING_NEW = 99  # Airflow marks a task that exits with 99 as skipped, along with the tasks after it.


def run_check(force=False):
    release = releases.check()
    print(f"releases: {', '.join(releases.to_load())}{' (new)' if release else ''}")
    if updates.key():
        new = updates.check()
    else:
        print("API: skipped, because FDC_API_KEY is not set")
        new = bool(updates.waiting())
    if not (release or new or force):
        print("nothing new to load")
        sys.exit(NOTHING_NEW)


def run_finish():
    releases.finish()
    updates.finish()
    print(f"finished: {', '.join(releases.to_load() + updates.checks())}")


def run_download(force=False, only_new=False):
    """With only_new, a run that only has records from the API to add skips the full load."""
    if only_new and not force and not releases.waiting() and (config.SILVER / "records" / "_delta_log").exists():
        print("no new release")
        sys.exit(NOTHING_NEW)
    for r in releases.to_load():
        download.unpack(download.fetch(r))
        print(f"{r}: ready")


def run_bronze():
    for r in releases.to_load():
        folder = config.RAW / r
        rows = build_bronze(get_spark(), folder / "branded_food.csv", folder / "food.csv", r, config.BRONZE)
        print(f"{r}: {rows:,} rows")


def run_records():
    """Full load."""
    spark, silver = get_spark(), config.SILVER
    # Read the releases by name so a leftover folder can never slip in.
    bronze = spark.read.option("basePath", str(config.BRONZE)).parquet(
        *[str(config.BRONZE / f"release_date={r}") for r in releases.to_load()])
    newest, done = max(releases.to_load()), releases.read(releases.FINISHED)
    had = records.version(spark, silver, "records") if (silver / "records" / "_delta_log").exists() else None
    print(f"records: {records.load_all(spark, silver, bronze, config.RAW / f'{newest}.zip', config.RAW / newest / 'branded_food.csv'):,}")
    if had is not None and done and newest > max(done) and updates.checks():
        gone, all_ = records.missed(spark, silver, had, max(done))
        print(f"the monthly updates had missed {gone:,} of the {all_:,} records published since {max(done)}")


def run_merge(force=False):
    days = updates.waiting()
    if force or releases.waiting() or not days:
        print("nothing to merge: " + ("a full load covers it" if force or releases.waiting() else "no new records"))
        sys.exit(NOTHING_NEW)
    new, changed = records.add_new(get_spark(), config.SILVER, days)
    print(f"merged {', '.join(days)}: {new:,} new records, {changed:,} changed")


def run_history():
    spark = get_spark()
    versions_path = str(config.SILVER / "ingredient_versions")
    us = history.us_only(records.read(spark, config.SILVER, "records")).cache()
    history.ingredient_versions(us).write.mode("overwrite").parquet(versions_path)
    versions = spark.read.parquet(versions_path)
    history.products(us, versions).write.mode("overwrite").parquet(str(config.SILVER / "products"))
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


def run_changes():
    spark = get_spark()
    versions = spark.read.parquet(str(config.SILVER / "ingredient_versions"))
    folder = config.SILVER / "ingredient_changes"
    path, new, used = str(folder), folder.with_name("ingredient_changes_new"), folder / "_parser.sha256"
    code = hashlib.sha256(Path(parser.__file__).read_bytes()).hexdigest()
    before = spark.read.parquet(path) if used.exists() and used.read_text() == code else None
    print("  labels compared before are reused" if before else "  every label is compared")
    ingredient_changes(versions, before).write.mode("overwrite").parquet(str(new))
    (new / used.name).write_text(code)
    shutil.rmtree(folder, ignore_errors=True)
    new.rename(folder)
    spark.catalog.clearCache()
    out, expected = spark.read.parquet(path), versions.where("version > 1").count()
    if out.count() != expected:
        raise ValueError(f"changes: wrote {out.count():,} rows but expected {expected:,}")
    for r in out.groupBy("kind").count().orderBy(F.desc("count")).collect():
        print(f"  {r['kind']:<8} {r['count']:>8,}")
    lost = out.where(F.size("lost_organic") > 0)
    print(f"  lost organic: {lost.count():,} changes on {lost.select('barcode').distinct().count():,} products")


def run_nutrition():
    spark = get_spark()
    counts = nutrition.build(spark, records.read(spark, config.SILVER, "facts"),
                             spark.read.parquet(str(config.SILVER / "products")), config.SILVER / "nutrition")
    for name, n in sorted(counts.items(), key=lambda c: -c[1]):
        print(f"  {name:<12} {n:>8,}")


def run_health():
    for name, n in sorted(grades.build(get_spark(), config.SILVER).items()):
        print(f"  {name:<12} {n:>8,}")


def run_swaps():
    for name, n in swaps.build(config.SILVER).items():
        print(f"  {name:<14} {n:>9,}")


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


def run_sample():
    spark = get_spark()
    rows = sample.draw(spark.read.parquet(str(config.SILVER / "ingredient_changes")),
                       spark.read.parquet(str(config.SILVER / "products")))
    sample.write(rows)
    print(f"wrote {len(rows)} changes to {sample.SAMPLE}")


def run_final_sample():
    """200 changes on products never used to improve the parser."""
    spark = get_spark()
    rows = sample.draw(spark.read.parquet(str(config.SILVER / "ingredient_changes")),
                       spark.read.parquet(str(config.SILVER / "products")),
                       sample.FINAL_SIZE, sample.FINAL_SEED, sample.seen_barcodes(), "final")
    sample.write(rows, sample.FINAL)
    print(f"wrote {len(rows)} changes to {sample.FINAL}")


LATER = {"history": run_history, "changes": run_changes, "nutrition": run_nutrition, "health": run_health, "swaps": run_swaps, "report": run_report}
# "all" loads the release files. "update" only adds the records that "check" found.
# Drawing the labeling sample is a one-time step, so it is separate.
CHAINS = {"all": {"download": run_download, "bronze": run_bronze, "records": run_records} | LATER, "update": {"merge": run_merge} | LATER}
STEPS = CHAINS["all"] | CHAINS["update"] | {"check": run_check, "finish": run_finish, "sample": run_sample, "final-sample": run_final_sample}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="ingredient_tracker")
    ap.add_argument("step", choices=[*STEPS, *CHAINS])
    ap.add_argument("--force", action="store_true", help="check, download, merge: load every release again even when nothing is new")
    ap.add_argument("--only-new", action="store_true", help="download: stop when there is no new release")
    args = ap.parse_args()
    if args.step in CHAINS:
        # A fresh process per step, so one step's memory is released before the next begins.
        for name in CHAINS[args.step]:
            if code := subprocess.call([sys.executable, "-m", "ingredient_tracker", name]):
                sys.exit(code)
    else:
        options = {"check": {"force": args.force}, "merge": {"force": args.force}, "download": {"force": args.force, "only_new": args.only_new}}
        start = time.time()
        STEPS[args.step](**options.get(args.step, {}))
        print(f"[{args.step}] {time.time() - start:.0f}s")
