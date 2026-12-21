# Silver: read Bronze via OneLake, deduplicate, enforce types and basic quality rules.
# Writes directly to a configured OneLake path; no default Lakehouse binding required.
from pyspark.sql import functions as F

workspace_id = "__BRONZE_WORKSPACE_ID__"
bronze_id = "__BRONZE_ID__"
bronze_path = f"abfss://{workspace_id}@onelake.dfs.fabric.microsoft.com/{bronze_id}/Tables/bronze_orders"
source = spark.read.format("delta").load(bronze_path)
clean = (source.dropDuplicates(["order_id"])
    .filter(F.col("order_id").isNotNull() & F.col("order_date").isNotNull())
    .filter((F.col("quantity") > 0) & (F.col("unit_price") >= 0))
    .withColumn("revenue", F.round(F.col("quantity") * F.col("unit_price"), 2)))
target_workspace_id = "__SILVER_WORKSPACE_ID__"
target_lakehouse_id = "__SILVER_ID__"
output_path = f"abfss://{target_workspace_id}@onelake.dfs.fabric.microsoft.com/{target_lakehouse_id}/Tables/silver_orders"
clean.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(output_path)
print("Silver rows:", spark.read.format("delta").load(output_path).count())
