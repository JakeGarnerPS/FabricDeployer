# Optional development template. Not deployed automatically.
# Adapt primary key and table paths for a real incremental source.
from delta.tables import DeltaTable

def merge_upserts(source_df, target_path, key):
    if DeltaTable.isDeltaTable(spark, target_path):
        target = DeltaTable.forPath(spark, target_path)
        # Ensure key is validated/escaped by configuration before using in SQL expression.
        if not key.isidentifier():
            raise ValueError("Invalid key")
        (target.alias("t").merge(source_df.alias("s"), f"t.{key} = s.{key}")
            .whenMatchedUpdateAll().whenNotMatchedInsertAll().execute())
    else:
        source_df.write.format("delta").mode("errorifexists").save(target_path)
