"""Deploy configured Fabric medallion resources; never delete existing resources."""
import argparse
import base64
import json
import logging
from pathlib import Path
from fabric_client import FabricClient, FabricError
from topology import LAYERS, validate, workspace_names
from pipeline import definition as pipeline_definition, ensure_pipeline

ROOT = Path(__file__).resolve().parents[1]

def find_one(items, name, kind):
    matches = [i for i in items if i.get("displayName", "").casefold() == name.casefold()]
    if len(matches) > 1:
        raise FabricError(f"Ambiguous {kind}: {name}")
    return matches[0] if matches else None

def ensure(api, path, name, kind, payload):
    existing = find_one(api.list_all(path), name, kind)
    if existing:
        print(f"REUSE {kind} {name}: {existing['id']}")
        return existing['id']
    created = api.request("POST", path, payload)
    if not created.get("id"):
        created = find_one(api.list_all(path), name, kind)
    if not created:
        raise FabricError(f"{kind} {name} not listed after creation; inspect Fabric")
    print(f"CREATE {kind} {name}: {created['id']}")
    return created['id']

def notebook_definition(layer, workspace_ids, lakehouse_ids, config=None, ops_ids=None):
    source = (ROOT / "notebooks" / f"{layer}.py").read_text()
    for key in LAYERS:
        source = source.replace(f"__{key.upper()}_WORKSPACE_ID__", workspace_ids[key])
        source = source.replace(f"__{key.upper()}_ID__", lakehouse_ids[key])
    if config and config.get("logging", {}).get("enabled", False) and layer in LAYERS:
        # Wrap every layer execution with start/end/failure audit events.
        # A logging failure is deliberately surfaced, not silently discarded.
        helper = (ROOT / "notebooks/shared/logging.py").read_text()
        helper = helper.replace("OPS_WORKSPACE_ID", "OPS_WORKSPACE_ID").replace("OPS_LAKEHOUSE_ID", "OPS_LAKEHOUSE_ID")
        header = (f'OPS_WORKSPACE_ID = "{ops_ids[0]}"\n'
                  f'OPS_LAKEHOUSE_ID = "{ops_ids[1]}"\n'
                  f'OPS_ENVIRONMENT = "{config["environment"]}"\n')
        header += helper + "\nfrom datetime import datetime, timezone\nimport uuid\n"
        header += f'_ops_run_id = str(uuid.uuid4())\n_ops_started = datetime.now(timezone.utc)\n_ops_layer = "{layer}"\n'
        header += f'_ops_notebook = "{config["notebooks"][layer]}"\n'
        header += 'init_ops_tables()\nlog_run(_ops_run_id, OPS_ENVIRONMENT, _ops_layer, _ops_notebook, "STARTED", _ops_started, None)\n'
        indented = "\n".join("    " + line for line in source.splitlines())
        source = (header + "\ntry:\n" + indented + "\n"
            + '    log_event(_ops_run_id, _ops_layer, "INFO", "Completed successfully")\n'
            + '    log_run(_ops_run_id, OPS_ENVIRONMENT, _ops_layer, _ops_notebook, "SUCCEEDED", _ops_started, datetime.now(timezone.utc))\n'
            + 'except Exception as _ops_exc:\n'
            + '    log_error(_ops_run_id, _ops_layer, _ops_exc)\n'
            + '    log_run(_ops_run_id, OPS_ENVIRONMENT, _ops_layer, _ops_notebook, "FAILED", _ops_started, datetime.now(timezone.utc))\n'
            + '    raise\n')
    if "__" in source and ("__WORKSPACE_ID__" in source or "__BRONZE_ID__" in source):
        raise ValueError("Unresolved notebook placeholders")
    notebook = {"nbformat": 4, "nbformat_minor": 5,
        "metadata": {"kernelspec": {"name": "synapse_pyspark", "display_name": "Synapse PySpark"},
                     "language_info": {"name": "python"}},
        "cells": [{"cell_type": "code", "metadata": {}, "source": source.splitlines(True),
                   "execution_count": None, "outputs": []}]}
    payload = base64.b64encode(json.dumps(notebook).encode()).decode()
    return {"format": "ipynb", "parts": [{"path": "artifact.content.ipynb", "payload": payload,
                                           "payloadType": "InlineBase64"}]}

def deploy(api, config):
    names = workspace_names(config)
    workspaces = {}
    for name in dict.fromkeys(names.values()):
        workspaces[name] = ensure(api, "/workspaces", name, "workspace",
                                  {"displayName": name, "capacityId": config["capacity_id"]})
    wid = {layer: workspaces[names[layer]] for layer in LAYERS}
    lakehouses = {layer: ensure(api, f"/workspaces/{wid[layer]}/lakehouses",
        config["lakehouses"][layer], "lakehouse", {"displayName": config["lakehouses"][layer]})
        for layer in LAYERS}
    ops = config.get("logging", {})
    ops_ids = None
    if ops.get("enabled", False):
        ops_wid = wid["bronze"]
        ops_lid = ensure(api, f"/workspaces/{ops_wid}/lakehouses", ops["lakehouse"],
                         "operations lakehouse", {"displayName": ops["lakehouse"]})
        ops_ids = (ops_wid, ops_lid)
    notebooks = {}
    for layer in LAYERS:
        path = f"/workspaces/{wid[layer]}/notebooks"
        name = config["notebooks"][layer]
        definition = notebook_definition(layer, wid, lakehouses, config, ops_ids)
        existing = find_one(api.list_all(path), name, "notebook")
        if existing:
            api.request("POST", f"{path}/{existing['id']}/updateDefinition", {"definition": definition})
            notebooks[layer] = existing['id']
            print(f"UPDATE notebook {name}: {existing['id']}")
        else:
            notebooks[layer] = ensure(api, path, name, "notebook", {"displayName": name, "definition": definition})
    if ops_ids:
        helper = (ROOT / "notebooks/shared/logging.py").read_text()
        for source_file, name_key in (("ops_bootstrap", "bootstrap_notebook"),
                                      ("ops_logging_reference", "utility_notebook"),
                                      ("ops_health", "health_notebook")):
            code = (ROOT / "notebooks" / (source_file + ".py")).read_text()
            code = code.replace("__OPS_LOGGING_HELPERS__", helper)
            code = f'OPS_WORKSPACE_ID = "{ops_ids[0]}"\nOPS_LAKEHOUSE_ID = "{ops_ids[1]}"\n' + code
            # Reuse the same ipynb definition builder as layer notebooks.
            import base64 as _b64
            notebook = {"nbformat": 4, "nbformat_minor": 5,
                "metadata": {"kernelspec": {"name": "synapse_pyspark", "display_name": "Synapse PySpark"},
                             "language_info": {"name": "python"}},
                "cells": [{"cell_type": "code", "metadata": {}, "source": code.splitlines(True),
                           "execution_count": None, "outputs": []}]}
            encoded = _b64.b64encode(json.dumps(notebook).encode()).decode()
            definition = {"format": "ipynb", "parts": [{"path": "artifact.content.ipynb", "payload": encoded,
                "payloadType": "InlineBase64"}]}
            path = f"/workspaces/{ops_ids[0]}/notebooks"
            name = ops[name_key]
            existing = find_one(api.list_all(path), name, "operations notebook")
            if existing:
                api.request("POST", f"{path}/{existing['id']}/updateDefinition", {"definition": definition})
                print(f"UPDATE operations notebook {name}")
            else:
                ensure(api, path, name, "operations notebook", {"displayName": name, "definition": definition})
    if config.get("deploy_pipeline", True):
        # Orchestrator lives with Bronze for multi-workspace deployments.
        ensure_pipeline(api, wid['bronze'], config['pipeline_name'], pipeline_definition(wid, notebooks))
    print("Deployment complete. Validate notebook execution and OneLake permissions before scheduling.")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--plan", action="store_true", help="Validate and display intended resources only")
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    validate(config)
    if args.plan:
        print(json.dumps({"workspaces": workspace_names(config), "lakehouses": config['lakehouses'],
                          "notebooks": config['notebooks'], "pipeline": config.get('pipeline_name') if config.get('deploy_pipeline', True) else None}, indent=2))
        return
    deploy(FabricClient(), config)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        main()
    except (FabricError, ValueError, KeyError, OSError) as error:
        logging.error("Deployment failed: %s", error)
        raise SystemExit(1)
