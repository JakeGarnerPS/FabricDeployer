# Run this once after deployment and again after schema upgrades if needed.
# Tables are Delta paths inside the dedicated operations Lakehouse.
__OPS_LOGGING_HELPERS__
init_ops_tables()
print("Operations Delta tables initialized:", ", ".join(OPS_SCHEMAS))
