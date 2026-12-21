# Watermark manager template for incremental Fabric ingestion.
# OPTIONAL: requires Spark, Delta and a configured operations Lakehouse.
# Uses Delta MERGE with a composite (client, environment, source_name) key.
# Commit a watermark ONLY AFTER the target write has completed successfully.
# Store watermark values as UTC ISO-8601 strings (e.g. 2026-01-01T00:00:00Z).
# This is a starter: concurrent jobs updating the same key require external locking.
from datetime import datetime, timezone
from delta.tables import DeltaTable
from pyspark.sql.types import StructType, StructField, StringType, TimestampType

WATERMARK_SCHEMA = StructType([
    StructField('client', StringType(), False),
    StructField('environment', StringType(), False),
    StructField('source_name', StringType(), False),
    StructField('watermark_value', StringType(), False),
    StructField('updated_at', TimestampType(), False),
    StructField('run_id', StringType(), False),
])


def ensure_watermark_table(table_path):
    # No overwrite or delete. A race on initial creation must be handled by the caller.
    if not DeltaTable.isDeltaTable(spark, table_path):
        spark.createDataFrame([], WATERMARK_SCHEMA).write.format('delta').mode('errorifexists').save(table_path)


def read_watermark(table_path, client, environment, source_name, default=None):
    # Column predicates avoid interpolating untrusted values into SQL expressions.
    from pyspark.sql import functions as F
    if not DeltaTable.isDeltaTable(spark, table_path):
        return default
    rows = (spark.read.format('delta').load(table_path)
        .where((F.col('client') == client) & (F.col('environment') == environment)
               & (F.col('source_name') == source_name))
        .select('watermark_value').limit(2).collect())
    if len(rows) > 1:
        raise ValueError('Duplicate watermark keys detected')
    return rows[0]['watermark_value'] if rows else default


def commit_watermark(table_path, client, environment, source_name, watermark_value, run_id):
    # Parse and normalize to UTC; reject malformed timestamps.
    parsed = datetime.fromisoformat(watermark_value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Watermark must include a timezone')
    normalized = parsed.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')
    ensure_watermark_table(table_path)
    incoming = spark.createDataFrame([(client, environment, source_name, normalized,
        datetime.now(timezone.utc), run_id)], WATERMARK_SCHEMA)
    # Monotonic advancement protects against an older completed run regressing the value.
    target = DeltaTable.forPath(spark, table_path)
    condition = ('t.client = s.client AND t.environment = s.environment '
                 'AND t.source_name = s.source_name')
    (target.alias('t').merge(incoming.alias('s'), condition)
        .whenMatchedUpdate(condition='s.watermark_value > t.watermark_value', set={
            'watermark_value': 's.watermark_value', 'updated_at': 's.updated_at', 'run_id': 's.run_id'})
        .whenNotMatchedInsertAll().execute())
    return normalized

# Usage example:
# path = 'abfss://<workspace-id>@onelake.dfs.fabric.microsoft.com/<ops-lakehouse-id>/Tables/ops_watermarks'
# last = read_watermark(path, 'contoso', 'dev', 'sales', default='1900-01-01T00:00:00Z')
# filtered = source_df.filter(F.col('modified_at') > F.to_timestamp(F.lit(last)))
# ... write filtered data to Delta, validate success, THEN:
# commit_watermark(path, 'contoso', 'dev', 'sales', new_high_watermark, run_id)
# Do not advance on failed/partial writes. Choose a stable upper bound before extraction.
