"""Silver: one row per product, and one row per period an ingredient list was in effect."""
from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

from .config import US_MARKETS


def barcode(col: str) -> F.Column:
    """Digits only, without leading zeros, so 12, 13 and 14 digit forms of a barcode match."""
    digits = F.regexp_replace(F.regexp_replace(F.coalesce(F.col(col), F.lit("")), r"[^0-9]", ""), r"^0+", "")
    return F.when(F.length(digits) >= 6, digits)


def text(col: str) -> F.Column:
    """Trim every kind of whitespace (tabs, non-breaking spaces), which plain trim() leaves behind."""
    trimmed = F.regexp_replace(col, r"(?U)^\s+|\s+$", "")
    return F.nullif(trimmed, F.lit("")).alias(col)


def clean_records(bronze: DataFrame) -> DataFrame:
    """One row per USDA record. Releases overlap, so keep each record's newest copy."""
    newest = Window.partitionBy("fdc_id").orderBy(F.col("release_date").desc())
    return (
        bronze.withColumn("release_date", F.to_date("release_date"))
        .withColumn("rn", F.row_number().over(newest))
        .where("rn = 1")
        .select(
            F.col("fdc_id").cast("long").alias("fdc_id"),
            barcode("gtin_upc").alias("barcode"),
            F.to_date("available_date").alias("record_date"),
            F.to_date("modified_date").alias("label_date"),
            *[text(c) for c in (
                "product_name", "brand_owner", "brand_name", "ingredients", "package_weight",
                "branded_food_category", "data_source", "market_country", "trade_channel")],
        )
        .where(F.col("barcode").isNotNull() & F.col("record_date").isNotNull())
    )


def us_only(records: DataFrame) -> DataFrame:
    """Keep barcodes whose newest record is for the US market, with their full history."""
    newest = Window.partitionBy("barcode").orderBy(F.col("record_date").desc(), F.col("fdc_id").desc())
    return (
        records.withColumn("market_now", F.first("market_country").over(newest))
        .where(F.col("market_now").isin(US_MARKETS))
        .drop("market_now")
    )


def ingredient_versions(records: DataFrame) -> DataFrame:
    """Collapse repeated records into periods. A new period starts when the text changes.

    Blank ingredient lists are skipped: missing data is not evidence of a change.
    Text differences include formatting; deciding which are real changes is the next step.
    """
    order = Window.partitionBy("barcode").orderBy("record_date", "fdc_id")
    versions = Window.partitionBy("barcode").orderBy("version")
    changed = F.lag("ingredients").over(order).isNull() | (F.lag("ingredients").over(order) != F.col("ingredients"))
    return (
        records.where(F.col("ingredients").isNotNull())
        .withColumn("version", F.sum(changed.cast("int")).over(order))
        .groupBy("barcode", "version")
        .agg(
            F.first("ingredients").alias("ingredients"),
            F.min("record_date").alias("first_seen"),
            F.max("record_date").alias("last_seen"),
            F.count("*").alias("records"),
            F.min_by("fdc_id", F.struct("record_date", "fdc_id")).alias("first_fdc_id"),
        )
        .withColumn("replaced_on", F.lead("first_seen").over(versions))
        .withColumn("is_current", F.col("replaced_on").isNull())
    )


def food_service(channels: str) -> F.Column:
    """Sold to schools, restaurants or other kitchens, and not marked for any kind of store. Most records say nothing."""
    c = F.coalesce(F.col(channels), F.lit(""))
    return c.rlike("FOOD_SERVICE|CHILD_NUTRITION|INSTITUTIONAL") & ~c.rlike(
        "GROCERY|CONVENIENCE|DRUG|MASS_MERCHANDISING|MILITARY|CASH_AND_CARRY|SPECIALTY_RETAIL|VENDING")


def products(records: DataFrame, versions: DataFrame) -> DataFrame:
    """Latest details for each barcode, plus how fresh and how varied its history is."""
    newest = Window.partitionBy("barcode").orderBy(F.col("record_date").desc(), F.col("fdc_id").desc())
    latest = (
        records.withColumn("rn", F.row_number().over(newest)).where("rn = 1")
        .select("barcode", "product_name", "brand_name", "brand_owner", "branded_food_category",
                "package_weight", "data_source", F.col("fdc_id").alias("latest_fdc_id"), "label_date",
                food_service("trade_channel").alias("food_service"))
    )
    seen = records.groupBy("barcode").agg(
        F.min("record_date").alias("first_seen"), F.max("record_date").alias("last_verified"),
        F.count("*").alias("records"))
    counts = versions.groupBy("barcode").agg(F.count("*").alias("ingredient_versions"))
    return latest.join(seen, "barcode").join(counts, "barcode", "left").fillna(0, ["ingredient_versions"])
