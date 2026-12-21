# Optional: customize thresholds and fail a pipeline when data quality checks fail.
from pyspark.sql import functions as F

def assert_unique_nonnull(df, key):
    if df.filter(F.col(key).isNull()).limit(1).count():
        raise ValueError(f"Null key: {key}")
    if df.groupBy(key).count().filter("count > 1").limit(1).count():
        raise ValueError(f"Duplicate key: {key}")
