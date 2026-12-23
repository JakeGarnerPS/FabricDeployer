# Fabric ALM Deployment Pipelines

This is **different from** the Data Factory orchestration pipeline (`pl_medallion_orchestrator`) that runs Bronze, Silver, Gold notebooks.

## What gets created

With `workspace_prefix=demo_medallion` and `topology=layer_workspaces`:

| ALM pipeline | Development | Test | Production |
|---|---|---|---|
| `demo_medallion_bronze_deployment` | `demo_medallion_dev_bronze` | `demo_medallion_test_bronze` | `demo_medallion_prod_bronze` |
| `demo_medallion_silver_deployment` | `demo_medallion_dev_silver` | `demo_medallion_test_silver` | `demo_medallion_prod_silver` |
| `demo_medallion_gold_deployment` | `demo_medallion_dev_gold` | `demo_medallion_test_gold` | `demo_medallion_prod_gold` |

Existing workspaces and deployment pipelines are reused. Missing TEST and PROD workspaces are created using each environment's capacity ID. **No notebooks or data are deployed to TEST or PROD, and no content is promoted.** Existing stage assignments are never overwritten.

## Install into your repo

Copy `src/deployment_pipelines.py`, `tests/test_deployment_pipelines.py`, and this guide into the corresponding directories on branch `example_client_deployment`.

Requires `requests`, `azure-identity`, Azure CLI and `az login` (same dependencies as the current deployer). Run from the repository root:

```bash
python -m unittest discover -s tests -p 'test_deployment_pipelines.py' -v
python src/deployment_pipelines.py --config-dir config --plan
python src/deployment_pipelines.py --config-dir config --apply
```

The `dev.json`, `test.json`, and `prod.json` files must all exist, each with `environment`, `workspace_prefix`, `topology=layer_workspaces`, and a valid `capacity_id`. The script does not need workspace IDs. It does not edit existing config files.

## Permissions

- The signed-in identity must be able to create workspaces and assign them to the specified Fabric capacities.
- Creating deployment pipelines requires `Pipeline.ReadWrite.All` delegated scope and appropriate Fabric permissions.
- Assigning workspaces requires **deployment pipeline Admin and workspace Admin** roles, with `Pipeline.ReadWrite.All` and `Workspace.ReadWrite.All` delegated scopes. Service principals additionally require the relevant Fabric tenant settings.
- A workspace cannot be assigned to another deployment pipeline stage. The script stops rather than stealing an assignment.

## Operational safeguards

- `--plan` makes no network calls and changes nothing.
- `--apply` creates missing workspaces, then pipelines, then stage assignments.
- Re-running is safe for correctly named, correctly assigned resources.
- If an existing stage points at a different workspace, the script fails rather than unassigning it.
- Workspace capacity of an existing workspace is not changed or validated.
- This does **not** trigger Fabric deployment stage content promotion. Use Fabric UI or a separately approved release process to promote content later.
- Test/Prod workspaces are initially empty. Fabric deployment pipelines can populate them when you explicitly deploy content.

## References

- https://learn.microsoft.com/en-us/rest/api/fabric/core/deployment-pipelines/create-deployment-pipeline
- https://learn.microsoft.com/en-us/rest/api/fabric/core/deployment-pipelines/assign-workspace-to-stage
- https://learn.microsoft.com/en-us/rest/api/fabric/core/deployment-pipelines/list-deployment-pipeline-stages
