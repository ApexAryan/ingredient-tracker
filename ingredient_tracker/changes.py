"""Silver: compare each ingredient list with the one before it."""
from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

from .parser import compare

RESULT = T.StructType([
    T.StructField("kind", T.StringType()),
    T.StructField("added", T.ArrayType(T.StringType())),
    T.StructField("removed", T.ArrayType(T.StringType())),
    T.StructField("lost_organic", T.ArrayType(T.StringType())),
])


@F.udf(RESULT)
def compare_udf(old, new):
    c = compare(old, new)
    return c.kind, c.added, c.removed, c.lost_organic


ANSWER = [f.name for f in RESULT]


def ingredient_changes(versions: DataFrame, before: DataFrame | None = None) -> DataFrame:
    """One row per text change. seen_on is when USDA first showed the new label.

    before is this table from an earlier run with the same parser. Two labels it already compared are not compared again."""
    order = Window.partitionBy("barcode").orderBy("version")
    pairs = (
        versions.withColumn("old_ingredients", F.lag("ingredients").over(order))
        .where("version > 1")
        .select("barcode", "version", F.col("first_seen").alias("seen_on"), "old_ingredients", F.col("ingredients").alias("new_ingredients"))
    )
    labels = ["old_ingredients", "new_ingredients"]
    compare_all = lambda df: df.withColumn("result", compare_udf(*labels)).select(*pairs.columns, "result.*")
    if before is None:
        compared = compare_all(pairs)
    else:
        known = before.select(*labels, *ANSWER).dropDuplicates(labels)
        compared = pairs.join(known, labels).select(*pairs.columns, *ANSWER).unionByName(compare_all(pairs.join(known, labels, "left_anti")))
    return compared.withColumn("is_real", F.col("kind").isin("change", "rewrite")) \
        .select("barcode", "version", "seen_on", *ANSWER, *labels, "is_real")
