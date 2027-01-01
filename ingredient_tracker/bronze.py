"""Bronze: one release's CSVs as Parquet, unchanged apart from joining the product name."""
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

COLUMNS = [
    "fdc_id", "gtin_upc", "brand_owner", "brand_name", "ingredients", "package_weight",
    "branded_food_category", "data_source", "market_country", "modified_date", "available_date", "trade_channel",
]


def read_csv(spark: SparkSession, path: Path) -> DataFrame:
    # USDA escapes quotes by doubling them. Everything stays a string so leading zeros survive.
    return spark.read.csv(str(path), header=True, quote='"', escape='"', mode="FAILFAST")


def count_lines(path: Path) -> int:
    with path.open("rb") as f:
        return sum(chunk.count(b"\n") for chunk in iter(lambda: f.read(1 << 20), b""))


def build_bronze(spark: SparkSession, branded: Path, food: Path, release: str, out: Path) -> int:
    names = read_csv(spark, food).select("fdc_id", F.col("description").alias("product_name"))
    df = read_csv(spark, branded).select(*COLUMNS).join(names, "fdc_id", "left")
    target = out / f"release_date={release}"
    df.write.mode("overwrite").parquet(str(target))

    # USDA fields contain no line breaks, so lines minus the header must equal rows.
    rows, expected = spark.read.parquet(str(target)).count(), count_lines(branded) - 1
    if rows != expected:
        raise ValueError(f"{release}: wrote {rows:,} rows but the CSV has {expected:,}")
    return rows
