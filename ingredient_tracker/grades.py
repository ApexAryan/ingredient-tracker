"""Silver: the health grade of every product, with what counted for and against it."""
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql import types as T

from .health import FACTS, IMPROVED, additives_in, grade

COUNTED = ["calories", "sugar", "saturated_fat", "salt", "sweetener", "additives", "fiber", "protein", "produce", "whole_grain"]
SCHEMA = T.StructType([
    T.StructField("grade", T.StringType()), T.StructField("grade_status", T.StringType()), T.StructField("kind", T.StringType()),
    T.StructField("score", T.DoubleType()), T.StructField("produce_share", T.DoubleType()),
    *[T.StructField(f"{c}_points", T.DoubleType()) for c in COUNTED],
    T.StructField("additives", T.ArrayType(T.StringType())),
])


@F.udf(SCHEMA)
def grade_udf(name, category, ingredients, *facts):
    g = grade(dict(zip(FACTS, facts)), name, category, ingredients, IMPROVED)
    return (g.grade, g.status, g.kind, None if g.score is None else float(g.score), g.produce,
            *[None if g.score is None else round(float(g.points.get(c, 0)), 2) for c in COUNTED], list(additives_in(ingredients)))


def grades(products: DataFrame, versions: DataFrame, nutrition: DataFrame) -> DataFrame:
    """One row per product. Points above zero count against the food, points below zero for it."""
    current = versions.where("is_current").select("barcode", "ingredients")
    return (
        products.select("barcode", "product_name", "branded_food_category")
        .join(current, "barcode", "left").join(nutrition, "barcode")
        .select("barcode", grade_udf("product_name", "branded_food_category", "ingredients", *FACTS).alias("g"))
        .select("barcode", "g.*")
    )


def build(spark: SparkSession, silver: Path) -> dict[str, int]:
    read = lambda table: spark.read.parquet(str(silver / table))
    out = str(silver / "health")
    grades(read("products"), read("ingredient_versions"), read("nutrition")).write.mode("overwrite").parquet(out)
    counts = {r[0]: r["count"] for r in spark.read.parquet(out).groupBy(F.coalesce("grade", "grade_status")).count().collect()}
    if (rows := sum(counts.values())) != (expected := read("products").count()):
        raise ValueError(f"health: wrote {rows:,} rows but there are {expected:,} products")
    return counts
