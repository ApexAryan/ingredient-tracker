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


def ingredient_changes(versions: DataFrame) -> DataFrame:
    """One row per text change. seen_on is when USDA first showed the new label."""
    order = Window.partitionBy("barcode").orderBy("version")
    return (
        versions.withColumn("old_ingredients", F.lag("ingredients").over(order))
        .where("version > 1")
        .withColumn("result", compare_udf("old_ingredients", "ingredients"))
        .select("barcode", "version", F.col("first_seen").alias("seen_on"), "result.*",
                "old_ingredients", F.col("ingredients").alias("new_ingredients"))
        .withColumn("is_real", F.col("kind").isin("change", "rewrite"))
    )
