"""Silver: nutrition facts for each product's newest USDA record, per 100 g (or 100 ml for liquids).

USDA lists one row per food and nutrient. Here they become one row per product, with a status that
says whether the numbers can be trusted enough to grade the product.
"""
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql import types as T

from .bronze import read_csv
from .history import text

NUTRIENTS = {
    1008: "kcal", 1003: "protein", 1005: "carbs", 1004: "fat", 1258: "saturated_fat", 1257: "trans_fat",
    1079: "fiber", 2000: "sugar", 1235: "added_sugar", 1093: "sodium_mg", 1086: "sugar_alcohol",
}
# Needed for a grade. Fiber is useful but optional, so a product without it can still be graded.
REQUIRED = ["kcal", "protein", "carbs", "fat", "saturated_fat", "sugar", "sodium_mg"]
SERVING = ["serving_size", "serving_size_unit", "household_serving_fulltext", "not_a_significant_source_of",
           "preparation_state_code"]
UNITS = {"g": "g", "grm": "g", "gm": "g", "ml": "ml", "mlt": "ml"}

GRAMS = {"KG": 1000, "KGM": 1000, "G": 1, "GR": 1, "GM": 1, "GRM": 1, "GRAM": 1, "GRAMS": 1, "MG": None,
         "OZ": 28.35, "ONZ": 28.35, "LB": 453.6, "LBS": 453.6, "LBR": 453.6}
MILLILITERS = {"L": 1000, "LT": 1000, "LTR": 1000, "LITER": 1000, "ML": 1, "MLT": 1, "FL OZ": 29.57, "FLOZ": 29.57,
               "OZA": 29.57, "PT": 473.2, "QT": 946.4, "QTS": 946.4, "QUART": 946.4, "GAL": 3785, "GLL": 3785}
AMOUNT = re.compile(r"(\d*\.?\d+)\s*(FL\.? ?OZ|[A-Z]+)")
METRIC = {"KG", "KGM", "G", "GR", "GM", "GRM", "GRAM", "GRAMS", "L", "LT", "LTR", "LITER", "ML", "MLT"}


def package_size(weight: str | None) -> tuple[float | None, str | None]:
    """'16 oz/454 g' -> (454.0, 'g'). The metric amount wins because it needs no conversion."""
    found = []
    for number, unit in AMOUNT.findall((weight or "").upper()):
        unit = unit.replace(".", "")
        unit = "FL OZ" if unit in ("FLOZ", "FL OZ") else unit
        for table, kind in ((GRAMS, "g"), (MILLILITERS, "ml")):
            if table.get(unit):
                found.append((unit in METRIC, float(number) * table[unit], kind))
    # Real packages run from a stick of gum to a restaurant sack. Anything else is a typing mistake.
    found = [f for f in found if 1 <= f[1] <= 25_000]
    if not found:
        return None, None
    _, amount, kind = max(found, key=lambda f: f[0])
    return round(amount, 1), kind


def status(serving: float | None, kcal, protein, carbs, fat, saturated_fat, sugar, sodium_mg, fiber, sugar_alcohol) -> str:
    """'ok', 'missing', or 'implausible' when the numbers cannot all be true.

    Labels round to the nearest 5 or 10 calories and half or whole gram per serving. For a 5 g serving
    that is a large error per 100 g, so small servings get more room.
    """
    needed = [kcal, protein, carbs, fat, saturated_fat, sugar, sodium_mg]
    if any(v is None for v in needed):
        return "missing"
    if min(needed) < 0:
        return "implausible"
    per = 100 / serving if serving and serving > 0 else 1
    gram = min(per * 0.5, 15)
    if kcal > 910 + min(per * 5, 60) or protein + carbs + fat > 104 + 2 * gram or sodium_mg > 40_000:
        return "implausible"
    if saturated_fat > fat + 1 + gram or sugar > carbs + 1 + gram:
        return "implausible"
    # Fiber and sugar alcohols give little energy, and brands differ in how they count them.
    low = 4 * protein + 4 * max(carbs - (fiber or 0) - (sugar_alcohol or 0), 0) + 9 * fat
    high = 4 * protein + 4 * carbs + 9 * fat
    room = 10 + min(per * 10, 150)
    return "ok" if low * 0.8 - room <= kcal <= high * 1.2 + room else "implausible"


SUGARS = re.compile(r"\b(?:sugar|sucrose|corn syrup|honey|molasses|cane juice|cane syrup|agave|maple syrup)\b", re.I)
NOT_SUGAR = re.compile(r"sugar[- ]free|no sugar|zero sugar|sugar alcohol", re.I)


def hides_sugar(ingredients: str | None, serving: float | None, kcal, carbs, sugar) -> bool:
    """All zeros, though a sugar is one of the first three ingredients: USDA has records like this for regular Coke.

    A label may round a small serving down to zero, so those are believed."""
    if kcal or carbs or sugar or not serving or serving <= 5:
        return False
    first = " , ".join(re.split(r",(?![^(\[]*[)\]])", ingredients or "")[:3])
    return bool(SUGARS.search(first)) and not NOT_SUGAR.search(first)


@F.udf(T.StringType())
def status_udf(ingredients, serving, *values):
    found = status(serving, *values)
    kcal, _, carbs, _, _, sugar, *_ = values
    return "implausible" if found == "ok" and hides_sugar(ingredients, serving, kcal, carbs, sugar) else found


@F.udf(T.StructType([T.StructField("amount", T.DoubleType()), T.StructField("unit", T.StringType())]))
def package_udf(weight):
    return package_size(weight)


def nutrient_rows(spark: SparkSession, zip_path: Path, folder: Path) -> DataFrame:
    """The nutrients above, from a CSV that is unpacked only for as long as it is needed."""
    with zipfile.ZipFile(zip_path) as z:
        member = next(i for i in z.infolist() if Path(i.filename).name == "food_nutrient.csv")
        csv = folder / "food_nutrient.csv"
        with z.open(member) as src, csv.open("wb") as dst:
            shutil.copyfileobj(src, dst, 1 << 20)
    return (
        read_csv(spark, csv)
        .select(F.col("fdc_id").cast("long").alias("fdc_id"), F.col("nutrient_id").cast("int").alias("nutrient_id"),
                F.col("amount").cast("double").alias("amount"))
        .where(F.col("nutrient_id").isin(list(NUTRIENTS)) & F.col("amount").isNotNull())
    )


def wide(rows: DataFrame) -> DataFrame:
    """One row per record with a column for each nutrient."""
    out = rows.groupBy("fdc_id").pivot("nutrient_id", list(NUTRIENTS)).agg(F.max("amount"))
    for code, name in NUTRIENTS.items():
        out = out.withColumnRenamed(str(code), name)
    return out


def facts(rows: DataFrame, branded: DataFrame) -> DataFrame:
    """Everything a label says about nutrition, one row per record in branded."""
    serving = branded.select(F.col("fdc_id").cast("long").alias("fdc_id"), text("ingredients"), *[text(c) for c in SERVING])
    return serving.join(wide(rows), "fdc_id", "left").select("fdc_id", "ingredients", *SERVING, *NUTRIENTS.values())


def facts_from_release(spark: SparkSession, zip_path: Path, branded: Path, wanted: DataFrame, write) -> None:
    """Facts for the wanted records. write() saves them while the unpacked file still exists."""
    with tempfile.TemporaryDirectory(dir=zip_path.parent, prefix="nutrients-") as folder:
        ours = lambda df: df.join(F.broadcast(wanted.select("fdc_id")), "fdc_id", "left_semi")
        write(facts(ours(nutrient_rows(spark, zip_path, Path(folder))),
                    ours(read_csv(spark, branded).withColumn("fdc_id", F.col("fdc_id").cast("long")))))


def nutrition(products: DataFrame, facts: DataFrame) -> DataFrame:
    """One row per product, whether or not it has nutrition facts."""
    names = products.select("barcode", F.col("latest_fdc_id").alias("fdc_id"), "package_weight")
    df = names.join(facts, "fdc_id", "left")

    # Small labels may leave a line out if they say "not a significant source of ...". That means about zero.
    note = F.coalesce(F.upper("not_a_significant_source_of"), F.lit(""))
    for name, words in {"saturated_fat": "SATURATED", "trans_fat": "TRANS", "fiber": "FIBER",
                        "sugar": "TOTAL SUGAR|(?<!ADDED )SUGARS", "added_sugar": "ADDED SUGAR", "sodium_mg": "SODIUM"}.items():
        listed = note.rlike(f"{words}|OTHER NUTRIENTS")
        df = df.withColumn(name, F.when(F.col(name).isNull() & F.col("kcal").isNotNull() & listed, 0.0).otherwise(F.col(name)))
    # A part cannot be more than the whole.
    for name, whole in {"saturated_fat": "fat", "trans_fat": "fat", "sugar": "carbs", "fiber": "carbs", "added_sugar": "sugar"}.items():
        df = df.withColumn(name, F.when(F.col(name).isNull() & (F.col(whole) == 0), 0.0).otherwise(F.col(name)))

    size, unit = F.col("serving_size").cast("double"), F.lower("serving_size_unit")
    known = F.create_map(*[F.lit(x) for pair in UNITS.items() for x in pair])
    return (
        df.withColumn("serving_unit", known[unit])
        .withColumn("serving_size", F.when(F.col("serving_unit").isNotNull() & (size > 0), size))
        .withColumn("status", status_udf("ingredients", "serving_size", *REQUIRED, "fiber", "sugar_alcohol"))
        .withColumn("package", package_udf("package_weight"))
        .select("barcode", "fdc_id", "status", *NUTRIENTS.values(), "serving_size", "serving_unit",
                F.col("household_serving_fulltext").alias("household_serving"),
                F.col("package.amount").alias("package_amount"), F.col("package.unit").alias("package_unit"),
                F.coalesce(F.col("preparation_state_code") == "PREPARED", F.lit(False)).alias("as_prepared"))
    )


def build(spark: SparkSession, facts: DataFrame, products: DataFrame, out: Path) -> dict[str, int]:
    nutrition(products, facts).write.mode("overwrite").parquet(str(out))
    counts = {r["status"]: r["count"] for r in spark.read.parquet(str(out)).groupBy("status").count().collect()}
    if (rows := sum(counts.values())) != (expected := products.count()):
        raise ValueError(f"nutrition: wrote {rows:,} rows but there are {expected:,} products")
    return counts
