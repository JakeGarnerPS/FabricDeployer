# Lightweight operational health check: counts and recent failures.
# Does not change data. Run after ops_bootstrap and at least one layer run.
__OPS_LOGGING_HELPERS__
for name in OPS_SCHEMAS:
    df = spark.read.format("delta").load(ops_path(name))
    print(name, "rows:", df.count())
print("Recent failures:")
spark.read.format("delta").load(ops_path("ops_runs")).filter("status = 'FAILED'").orderBy("started_at", ascending=False).show(10, truncate=True)
