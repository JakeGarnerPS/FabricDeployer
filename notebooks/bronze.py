# Bronze: repeatable demo source ingestion. Replace inline rows with your source connector.
# Writes directly to a configured OneLake path; no default Lakehouse binding required.
from pyspark.sql import functions as F

rows = [(1, "2026-01-01", "A", 2, 10.0), (2, "2026-01-01", "B", 1, 20.0),
        (3, "2026-01-02", "A", 3, 10.0), (3, "2026-01-02", "A", 3, 10.0)]
df = spark.createDataFrame(rows, "order_id long, order_date string, product string, quantity long, unit_price double")
df = df.withColumn("order_date", F.to_date("order_date")).withColumn("ingested_at", F.current_timestamp())
# Demo snapshot overwrite is intentional. Production ingestion should use append/MERGE and watermarking.
workspace_id = "__BRONZE_WORKSPACE_ID__"
lakehouse_id = "__BRONZE_ID__"
output_path = f"abfss://{workspace_id}@onelake.dfs.fabric.microsoft.com/{lakehouse_id}/Tables/bronze_orders"
df.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(output_path)
print("Bronze rows:", spark.read.format("delta").load(output_path).count())
