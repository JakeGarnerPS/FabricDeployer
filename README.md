# Fabric Medallion Deployment Framework v2

Configuration-driven Microsoft Fabric deployment for **Bronze → Silver → Gold**, suitable as a starting point for different clients. Includes two workspace topologies, REST-based provisioning, generated Fabric Data Pipeline orchestration, GitHub Actions, Azure DevOps YAML, and offline tests. All Python is commented. **This is a deployable starter, not a production-ready ingestion framework.**

## What it deploys

- A workspace and three Lakehouses (`single_workspace`), or three workspaces each containing its own Lakehouse (`layer_workspaces`).
- Three PySpark notebooks with environment-specific OneLake paths injected at deployment.
- A Fabric Data Pipeline (`pl_medallion_orchestrator`) in the shared workspace or Bronze workspace. It runs three notebook activities sequentially with success dependencies, retry=1 and timeout=12 hours.
- Existing named items are reused; existing notebook and pipeline definitions are updated. No deletes. This is **not** Fabric's ALM *deployment pipeline*; it is a **Data Factory orchestration pipeline**.

## Operations logging (new)

The deployment now also provisions an `lh_operations` Lakehouse, three operations notebooks (`00_ops_bootstrap`, `00_ops_logging_reference`, `00_ops_health_check`), and embeds reusable logging into each layer notebook. Run `00_ops_bootstrap` **once before running the orchestration pipeline** to create `ops_runs`, `ops_events`, `ops_errors`, and `ops_metrics` as Delta tables. Logging captures start/success/failure events, UTC timings and sanitized exception messages. See [docs/OPERATIONS.md](docs/OPERATIONS.md) for schemas, usage examples, limitations, and six optional development notebook templates. The optional templates are not deployed automatically. Configuration loading and watermark management are in `notebooks/optional/05_configuration_loader_template.py` and `06_watermark_manager_template.py`.

## Repository

```text
config/                  dev.json, test.json, prod.json, multi-workspace.example.json
src/                     fabric_client.py, topology.py, pipeline.py, deploy.py
notebooks/               bronze.py, silver.py, gold.py
.github/workflows/       validate.yml, deploy.yml
azure-pipelines.yml      Azure DevOps sample
requirements.txt         Azure Identity and requests
tests/                   offline validation
```

## Choose the architecture

| Setting | Workspace layout | Use case |
|---|---|---|
| `single_workspace` | `client_data_dev` with Bronze/Silver/Gold Lakehouses | Smaller clients, simpler access |
| `layer_workspaces` | `client_data_dev_bronze`, `_silver`, `_gold` | Separate workspace governance per layer |

Environments are always separate: `dev`, `test`, `prod`. Example `config/multi-workspace.example.json` shows the second layout. Rename or copy it to the environment file you want to deploy. The pipeline is created in the Bronze workspace for the multi-workspace layout and refers to notebooks in all three workspaces. Grant the execution identity access to all three.

## Requirements

1. Python 3.10+, `pip`, Fabric tenant, supported Fabric capacity GUID, and sufficient workspace creation/capacity permissions.
2. For local execution, Azure CLI and `az login`. For automation, a Microsoft Entra service principal with Fabric tenant settings, capacity/workspace permissions and federated credentials where supported.
3. Spark permissions and OneLake read/write access for each layer. Cross-workspace OneLake access must be granted.
4. Fabric REST API access to create Lakehouses, notebooks and Data Pipelines. This template uses `DefaultAzureCredential`; do not commit client secrets.

## Quick start

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
az login
python -m unittest discover -s tests
```

Edit `config/dev.json`: set `capacity_id` to the real capacity UUID, `workspace_prefix`, names and `topology`. Then:

```bash
python src/deploy.py --config config/dev.json --plan
python src/deploy.py --config config/dev.json
```

In Fabric, run `00_ops_bootstrap` to initialize logging tables, then inspect the pipeline's three notebook activities and run it manually. The demo Bronze notebook writes sample rows; Silver deduplicates and validates; Gold aggregates revenue. All notebooks use **explicit OneLake Delta paths** instead of a default Lakehouse attachment, so notebook binding is not a manual deployment step. Depending on your Fabric runtime, writing Delta directly to a Tables path may require table discovery/registration before the data appears as a Lakehouse table in the UI. Confirm in your tenant.

**WARNING:** The demo notebooks overwrite their target Delta paths. Do not run against real production tables. Replace sample ingestion and overwrite semantics before production.

## CI/CD choices

### GitHub Actions

- `.github/workflows/validate.yml` runs tests on PRs and main.
- `.github/workflows/deploy.yml` is **manual** (`workflow_dispatch`) and deploys the selected environment. Set up a GitHub Environment (`dev`, `test`, `prod`) and approval rules for test/prod. Configure Entra workload identity federation and environment secrets `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`. These are IDs, not client secrets.
- The workflow uses `azure/login@v2` and `DefaultAzureCredential`.

### Azure DevOps

- `azure-pipelines.yml` validates then deploys the selected environment using `AzureCLI@2`. Replace the service connection placeholder with your federated Azure Resource Manager service connection.
- For actual gated promotion, create separate deployment stages with Azure DevOps Environment approvals. The sample YAML is a **single environment deployment** and should not be mistaken for a fully approved multi-stage release pipeline.

### Promotion model

PR → automated tests → deploy dev → validate execution/data → approve test → deploy test → approve prod → deploy prod. Each deployment uses the **same source commit** and its environment JSON. For managed Fabric-native item promotion and automatic rebinding, consider Fabric deployment pipelines or `fabric-cicd` rather than direct per-environment REST upserts. This framework intentionally uses **direct REST deployments**, not native Fabric Git sync. GitHub/Azure DevOps are CI runners and source control, not the Fabric Git connection itself.

## Safety and rollback

- The script never deletes items. Repeated deployments update notebook/pipeline definitions; backup or tag a release before promotion.
- Existing workspace capacity is **not reassigned**. Verify capacity before running; name-based reuse can select an unintended workspace if names collide.
- Roll back code by checking out the previous release commit and redeploying the environment. This does **not** roll back Delta data; use Delta history/retention strategy separately.
- API errors return nonzero exit codes. `429` and transient `5xx` responses are retried. Asynchronous API operations are polled with a timeout. An ambiguous timeout should be investigated before retrying.
- No scheduled triggers are created; schedule only after verifying pipeline execution and permissions.

## Production extensions

Replace the sample rows with source ingestion and add secrets via Key Vault/managed identity, schema contracts, CDC/MERGE, watermarks, deterministic deduplication, quarantine/error tables, logging, monitoring, alerting, unit/integration tests and data quality gates. For Gold semantic models, add a separately versioned semantic model item and deployment rules.

## Reference docs

- [Fabric CI/CD overview](https://learn.microsoft.com/en-us/fabric/cicd/cicd-overview)
- [Fabric Data Pipeline definition](https://learn.microsoft.com/en-us/rest/api/fabric/articles/item-management/definitions/datapipeline-definition)
- [Create Data Pipeline](https://learn.microsoft.com/en-us/rest/api/fabric/datapipeline/items/create-data-pipeline)
- [Notebook definition](https://learn.microsoft.com/en-us/rest/api/fabric/articles/item-management/definitions/notebook-definition)
- [Fabric Lakehouse REST API](https://learn.microsoft.com/en-us/fabric/data-engineering/lakehouse-api)
- [Fabric end-to-end automation](https://learn.microsoft.com/en-us/fabric/cicd/tutorial-end-to-end-automation)

## Scope and provenance

This extends the clean starter created from the visible structure of [JakeGarnerPS/GitToFabricDeployment](https://github.com/JakeGarnerPS/GitToFabricDeployment). Original source files were not available for full comparison. The deployment has **offline tests only**, not a live Fabric tenant integration test. Pipeline JSON is built against the documented API schema but must be validated in your tenant before production use.

## Unit testing the configuration and watermark templates

The `tests/test_configuration_loader_unit.py` suite checks required fields, JSON parsing, unknown fields, environment, identifiers, batch-size boundaries, immutability, and mocked OneLake loading. `tests/test_watermark_manager_unit.py` tests missing/existing table behavior, watermark reads, duplicate keys, UTC normalization, merge invocation, and invalid timestamps using Spark/Delta mocks. Run `python -m unittest discover -s tests -v`. These are offline unit tests, not Fabric integration tests.

For a detailed testing guide, including per-module commands and Fabric integration checks, see [tests/README.md](tests/README.md).
