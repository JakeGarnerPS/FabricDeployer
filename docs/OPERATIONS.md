# Operations and logging guide

## Automatically deployed assets

A separate `lh_operations` Lakehouse is created in the shared workspace (single topology) or Bronze workspace (multi topology). Three notebooks are deployed:

1. `00_ops_bootstrap`: initializes four empty Delta tables. **Run once before executing the medallion pipeline**.
2. `00_ops_logging_reference`: contains the reusable helper API as readable notebook code.
3. `00_ops_health_check`: counts operational rows and displays recent failures.

The reusable source lives in `notebooks/shared/logging.py`. The deployment script embeds it in each Bronze/Silver/Gold notebook so each has a consistent, versioned logging contract without relying on cross-workspace `%run` references. If you edit the helper, redeploy to update all three layer notebooks.

## Tables

| Table | Purpose | Important columns |
|---|---|---|
| `ops_runs` | Run lifecycle records | run_id, environment, layer, notebook, status, started_at, ended_at, duration_seconds |
| `ops_events` | Diagnostic events | event_id, run_id, event_time, layer, level, message |
| `ops_errors` | Sanitized exceptions | error_id, run_id, error_time, layer, error_type, message |
| `ops_metrics` | Numeric measurements | metric_id, run_id, metric_time, layer, metric_name, metric_value, unit |

`ops_runs` is **append-only**: a run has a STARTED record and a SUCCEEDED/FAILED record with the same run_id. For current status, use the latest record per run_id. All timestamps are UTC. No personal data or credentials should be logged. The helper limits message length but **does not automatically redact secrets**; sanitize messages before passing them in.

## Example usage in a new notebook

The generated layer notebooks already include `log_run`, `log_event`, and `log_error`. To add a metric inside a layer notebook's business code, insert:

```python
log_metric(_ops_run_id, _ops_layer, "rows_written", output_df.count(), "rows")
log_event(_ops_run_id, _ops_layer, "INFO", "Validation complete")
```

For a completely new notebook, copy `notebooks/shared/logging.py` into its code, set `OPS_WORKSPACE_ID` and `OPS_LAKEHOUSE_ID` to the operations Lakehouse, call `init_ops_tables()`, and create a run_id. A future enhancement is a Fabric Environment library package or a shared Git-sourced notebook to avoid copying.

## Important operational limitations

- The tables are initialized **at notebook execution**, not at REST deployment time. Provisioning Lakehouses does not itself execute Spark.
- The logger uses individual Delta append writes and is suitable for a starter, not high-throughput telemetry. For high-volume logging, batch events or use a dedicated observability service.
- If an error occurs while writing failure logs, that logging exception may obscure the original error. Use the Fabric Monitor hub as the independent source of execution diagnostics.
- Cross-workspace logging requires the notebook execution identity to have write access to the operations Lakehouse.
- Delta table registration/discovery may vary by runtime when writing directly to Tables paths. Verify table visibility in Fabric after bootstrap.
- Set retention, access controls, and privacy classification before production use. Never log access tokens, connection strings, secrets, customer payloads or raw stack traces.
- Correlating runs across the whole pipeline is a future enhancement: each notebook currently generates its own run_id. Pipeline-level run ID propagation is not yet implemented.

## Suggested additional default notebooks

- `01_data_quality_template.py`: key null/uniqueness assertions.
- `02_incremental_merge_template.py`: Delta MERGE upsert starter.
- `03_schema_validation_template.py`: required-column contract check.
- `04_delta_maintenance_template.py`: safe placeholder for OPTIMIZE/VACUUM policy.

These four templates are under `notebooks/optional/` and are **not automatically deployed or executed**. Other worthwhile future assets: watermark/control table notebook, quarantine/replay notebook, source connector templates, reconciliation notebook, lineage metadata notebook, and a Fabric Environment dependency management template.

## New optional templates (v4)

- `notebooks/optional/05_configuration_loader_template.py`: validates client, environment, paths, primary key, watermark column and batch size; supports pipeline-provided JSON or OneLake JSON. **Do not store secrets in configuration files.**
- `notebooks/optional/06_watermark_manager_template.py`: initializes an `ops_watermarks` Delta table on first use, reads the last processed UTC watermark and advances it using Delta MERGE after successful ingestion. It is **not** automatically created, deployed or run.

### Watermark control table

| Column | Type | Meaning |
|---|---|---|
| `client` | string | Tenant/client scope |
| `environment` | string | dev/test/prod scope |
| `source_name` | string | Source identity |
| `watermark_value` | string | UTC ISO-8601 high watermark |
| `updated_at` | timestamp | Last update |
| `run_id` | string | Processing run that committed |

**Critical:** Only call `commit_watermark` after a durable target write. The template uses lexical ordering of normalized UTC ISO-8601 strings, so use a consistent timestamp precision for all writes. It does not provide cross-job locking or an exactly-once guarantee. For overlapping runs, implement an orchestration lock, idempotent MERGE and a stable extraction upper bound. Never advance a watermark based only on source extraction.
