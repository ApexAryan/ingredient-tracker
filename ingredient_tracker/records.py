"""Silver: the two Delta Lake tables that everything else is built from.

records   every version of every USDA record, one row per record
facts     the nutrition part of the records that are, or were, a product's newest

A full load replaces both from USDA's release files. In between, new records from the API are merged in by USDA's record
number, so running the same update twice changes nothing. Delta keeps the earlier versions of each table, and a run that
stops halfway leaves the last complete one in place.
"""
import shutil
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from . import history, nutrition, updates
from .bronze import COLUMNS

ROW = ", ".join(f"{c} string" for c in [*COLUMNS, "product_name", *nutrition.SERVING, "release_date"])


def name(silver: Path, table: str) -> str:
    """How SQL refers to a table. It has to be a full path."""
    return f"delta.`{(silver / table).resolve()}`"


def read(spark: SparkSession, silver: Path, table: str, version: int | None = None) -> DataFrame:
    options = {} if version is None else {"versionAsOf": version}
    return spark.read.format("delta").options(**options).load(str(silver / table))


def version(spark: SparkSession, silver: Path, table: str) -> int:
    return spark.sql(f"describe history {name(silver, table)} limit 1").first()["version"]


def replace(df: DataFrame, silver: Path, table: str) -> None:
    path = silver / table
    if path.exists() and not (path / "_delta_log").exists():  # from before this was a Delta table
        shutil.rmtree(path)
    df.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(str(path))


def merge(spark: SparkSession, df: DataFrame, silver: Path, table: str) -> tuple[int, int]:
    """Add new records and update changed ones. Returns how many of each."""
    df.createOrReplaceTempView("incoming")
    differs = " or ".join(f"t.{c} is distinct from s.{c}" for c in df.columns if c != "fdc_id")
    spark.sql(f"""merge into {name(silver, table)} t using incoming s on t.fdc_id = s.fdc_id
        when matched and ({differs}) then update set * when not matched then insert *""")
    done = spark.sql(f"describe history {name(silver, table)} limit 1").first()["operationMetrics"]
    return int(done["numTargetRowsInserted"]), int(done["numTargetRowsUpdated"])


def from_api(spark: SparkSession, days: list[str]) -> tuple[DataFrame, DataFrame]:
    """The records saved on those days: as rows like the release files, and their nutrients."""
    foods = [(day, food) for day in days for food in updates.load(day, updates.FOLDER)]
    rows = spark.createDataFrame([updates.row(f) | {"release_date": day} for day, f in foods], ROW)
    amounts = [(f["fdcId"], n, a) for _, f in foods for n, a in updates.amounts(f).items() if n in nutrition.NUTRIENTS]
    return rows, spark.createDataFrame(amounts, "fdc_id long, nutrient_id int, amount double")


def newest_of_each(records: DataFrame) -> DataFrame:
    """The record each US product gets its facts from."""
    return history.us_only(records).groupBy("barcode").agg(
        F.max_by("fdc_id", F.struct("record_date", "fdc_id")).alias("fdc_id")).select("fdc_id")


def load_all(spark: SparkSession, silver: Path, bronze: DataFrame, newest_zip: Path, newest_csv: Path) -> int:
    """Both tables from scratch: the releases, plus records from the API that are not in them yet."""
    days = updates.checks(updates.FOLDER)
    if days:
        rows, amounts = from_api(spark, days)
        bronze = bronze.withColumn("release_date", F.col("release_date").cast("string")).unionByName(
            rows.select(*COLUMNS, "product_name", "release_date"))
    # A product's labels repeat, so keeping them next to each other makes the files less than half the size.
    replace(history.clean_records(bronze).repartition("barcode").sortWithinPartitions("barcode", "record_date", "fdc_id"), silver, "records")
    records = read(spark, silver, "records")
    wanted = newest_of_each(records).cache()
    nutrition.facts_from_release(spark, newest_zip, newest_csv, wanted, lambda df: replace(df, silver, "facts"))
    if days:
        late = nutrition.facts(amounts, rows.dropDuplicates(["fdc_id"]))
        merge(spark, late.join(read(spark, silver, "facts"), "fdc_id", "left_anti"), silver, "facts")
    return records.count()


def add_new(spark: SparkSession, silver: Path, days: list[str]) -> tuple[int, int]:
    """Merge the records saved on those days into both tables."""
    rows, amounts = from_api(spark, days)
    counts = merge(spark, history.clean_records(rows), silver, "records")
    merge(spark, nutrition.facts(amounts, rows.dropDuplicates(["fdc_id"])), silver, "facts")
    return counts


def missed(spark: SparkSession, silver: Path, before: int, since: str) -> tuple[int, int]:
    """After a full load: how many records published after `since` were not there before it, and how many there are."""
    recent = read(spark, silver, "records").where(F.col("record_date") > since).select("fdc_id").cache()
    return recent.join(read(spark, silver, "records", before), "fdc_id", "left_anti").count(), recent.count()


def trim(spark: SparkSession, silver: Path) -> None:
    """Drop the files of earlier versions, so that only the newest is kept and uploaded."""
    spark.conf.set("spark.databricks.delta.retentionDurationCheck.enabled", "false")
    for table in ("records", "facts"):
        spark.sql(f"vacuum {name(silver, table)} retain 0 hours")
