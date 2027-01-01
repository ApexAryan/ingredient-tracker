import os

from pyspark.sql import SparkSession


# Every running task holds a whole Parquet row group in memory. Using all cores with the
# default 128 MB row groups can exhaust a 3 GB heap, so both are kept small on purpose.
ROW_GROUP_BYTES = 32 * 1024 * 1024


def get_spark(shuffle_partitions: int = 16) -> SparkSession:
    spark = (
        SparkSession.builder.appName("ingredient-tracker")
        .master(os.environ.get("SPARK_MASTER", "local[4]"))
        .config("spark.driver.memory", os.environ.get("SPARK_DRIVER_MEMORY", "3g"))
        .config("spark.sql.shuffle.partitions", shuffle_partitions)
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.hadoop.parquet.block.size", ROW_GROUP_BYTES)
        # Delta Lake, for the two tables that new records are merged into. Its files are added in the Dockerfile.
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .config("spark.databricks.delta.snapshotPartitions", 4)
        .config("spark.ui.enabled", "false")
        .config("spark.ui.showConsoleProgress", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")
    return spark
