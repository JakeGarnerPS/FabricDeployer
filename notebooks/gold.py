# Gold: aggregate a reporting-ready daily revenue table from Silver.
# Writes directly to a configured OneLake path; no default Lakehouse binding required.
from pyspark.sql import functions as F

workspace_id = "__SILVER_WORKSPACE_ID__"
silver_id = "__SILVER_ID__"
silver_path = f"abfss://{workspace_id}@onelake.dfs.fabric.microsoft.com/{silver_id}/Tables/silver_orders"
source = spark.read.format("delta").load(silver_path)
report = (source.groupBy("order_date", "product")
    .agg(F.sum("quantity").alias("units_sold"), F.round(F.sum("revenue"), 2).alias("total_revenue")))
target_workspace_id = "__GOLD_WORKSPACE_ID__"
target_lakehouse_id = "__GOLD_ID__"
output_path = f"abfss://{target_workspace_id}@onelake.dfs.fabric.microsoft.com/{target_lakehouse_id}/Tables/gold_daily_sales"
report.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(output_path)
print("Gold rows:", spark.read.format("delta").load(output_path).count())
