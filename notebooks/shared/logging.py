# Reusable Spark/Delta operational logging helpers.
# Deployed notebooks embed this module automatically, avoiding fragile %run imports.
# Avoid logging credentials, raw PII, customer payloads, or full exception traces.
import uuid
from datetime import datetime, timezone
from pyspark.sql.types import StructType, StructField, StringType, TimestampType, LongType, DoubleType

OPS_SCHEMAS = {
    "ops_runs": "run_id string, environment string, layer string, notebook string, status string, started_at timestamp, ended_at timestamp, duration_seconds double",
    "ops_events": "event_id string, run_id string, event_time timestamp, layer string, level string, message string",
    "ops_errors": "error_id string, run_id string, error_time timestamp, layer string, error_type string, message string",
    "ops_metrics": "metric_id string, run_id string, metric_time timestamp, layer string, metric_name string, metric_value double, unit string"
}

def ops_path(table):
    if table not in OPS_SCHEMAS:
        raise ValueError("Unknown operations table: " + table)
    return f"abfss://{OPS_WORKSPACE_ID}@onelake.dfs.fabric.microsoft.com/{OPS_LAKEHOUSE_ID}/Tables/{table}"

def init_ops_tables():
    # Create zero-row Delta tables with fixed schemas. Safe to rerun.
    for table, schema in OPS_SCHEMAS.items():
        path = ops_path(table)
        try:
            spark.read.format("delta").load(path).limit(0).collect()
        except Exception:
            spark.createDataFrame([], schema).write.format("delta").mode("errorifexists").save(path)

def _append(table, row):
    # Schema is explicit; append is non-destructive. Each log write is a small Spark job.
    spark.createDataFrame([row], OPS_SCHEMAS[table]).write.format("delta").mode("append").save(ops_path(table))

def log_event(run_id, layer, level, message):
    _append("ops_events", (str(uuid.uuid4()), run_id, datetime.now(timezone.utc), layer, level, str(message)[:1000]))

def log_error(run_id, layer, exc):
    # Restrict error detail to type and short message; do not record stack traces or data.
    _append("ops_errors", (str(uuid.uuid4()), run_id, datetime.now(timezone.utc), layer,
                           type(exc).__name__, str(exc)[:1000]))

def log_metric(run_id, layer, name, value, unit="count"):
    _append("ops_metrics", (str(uuid.uuid4()), run_id, datetime.now(timezone.utc), layer,
                            str(name)[:128], float(value), str(unit)[:32]))

def log_run(run_id, environment, layer, notebook, status, started_at, ended_at):
    duration = (ended_at - started_at).total_seconds() if ended_at else None
    _append("ops_runs", (run_id, environment, layer, notebook, status, started_at, ended_at, duration))
