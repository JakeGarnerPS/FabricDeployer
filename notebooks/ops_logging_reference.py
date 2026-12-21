# Reference notebook: available logging APIs and their usage.
# For actual jobs, the deployment script injects these helpers into each layer notebook.
__OPS_LOGGING_HELPERS__
print("Use log_event(run_id, layer, level, message)")
print("Use log_metric(run_id, layer, name, value, unit)")
print("Use log_error(run_id, layer, exception)")
print("Use log_run(run_id, environment, layer, notebook, status, started_at, ended_at)")
