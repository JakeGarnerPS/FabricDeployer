# One-command Fabric deployment

Add `src/deploy_all.py` and `tests/test_deploy_all.py` to your existing `FabricDeployer` repository. Keep the existing `src/deploy.py` and `src/deployment_pipelines.py` unchanged.

The wrapper executes these **four steps in order**:

1. Deploy DEV workspaces, Lakehouses, notebooks, operations assets and Data Factory orchestration pipeline.
2. Deploy TEST equivalents.
3. Deploy PROD equivalents.
4. Create or reuse three **Fabric ALM Deployment Pipelines**, assigning DEV, TEST and PROD workspaces for each Bronze/Silver/Gold layer.

## Commands (GitHub Codespaces terminal)

```bash
python -m unittest discover -s tests -p 'test_deploy_all.py' -v
python src/deploy_all.py --plan
python src/deploy_all.py --apply
```

## Configuration

`config/dev.json`, `config/test.json`, and `config/prod.json` must all exist, each with the matching `environment`, `topology=layer_workspaces`, `workspace_prefix`, and a valid Fabric `capacity_id`. The deployment scripts derive workspace names and obtain workspace IDs from Fabric.

## Caution

- `--apply` deploys items to **all three environments**, including PROD. Use `--plan` first and only run `--apply` once you have authorization for all three.
- The wrapper does **not** trigger content promotion through ALM deployment pipelines. That remains a separate, approval-controlled step.
- Existing notebooks and Data Factory pipeline definitions may be updated by `deploy.py`. Ensure your PROD config is appropriate before applying.
- If any step fails, later steps do not run. Rerun after resolving the issue; underlying scripts reuse named resources.
- The script assumes the original `deploy.py` and `deployment_pipelines.py` have the CLI interfaces provided in the earlier framework. If your branch changed those interfaces, adjust the wrapper commands.
- Run `00_ops_bootstrap` separately in each environment if required by your logging setup.

## Repository integration

The original `python src/deploy.py --config config/dev.json` command remains available for deploying only DEV. The new `deploy_all.py` is the **one-command all-environment option**.
