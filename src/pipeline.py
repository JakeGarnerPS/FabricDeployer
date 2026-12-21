"""Fabric DataPipeline item definition using documented TridentNotebook activities."""
import base64
import json

def definition(workspace_ids, notebook_ids):
    activities = []
    previous = None
    for layer in ("bronze", "silver", "gold"):
        name = f"run_{layer}"
        activities.append({
            "name": name, "type": "TridentNotebook",
            "dependsOn": [{"activity": previous, "dependencyConditions": ["Succeeded"]}] if previous else [],
            "policy": {"timeout": "0.12:00:00", "retry": 1, "retryIntervalInSeconds": 60},
            "typeProperties": {"notebookId": notebook_ids[layer], "workspaceId": workspace_ids[layer]}
        })
        previous = name
    body = {"properties": {"description": "Run Bronze, Silver and Gold in sequence", "activities": activities}}
    payload = base64.b64encode(json.dumps(body).encode()).decode()
    return {"parts": [{"path": "pipeline-content.json", "payload": payload, "payloadType": "InlineBase64"}]}

def ensure_pipeline(api, workspace_id, name, pipeline_definition):
    path = f"/workspaces/{workspace_id}/dataPipelines"
    existing = [x for x in api.list_all(path) if x.get("displayName", "").casefold() == name.casefold()]
    if len(existing) > 1:
        raise ValueError(f"Multiple pipelines named {name}")
    if existing:
        api.request("POST", f"{path}/{existing[0]['id']}/updateDefinition", {"definition": pipeline_definition})
        print(f"UPDATE pipeline {name}: {existing[0]['id']}")
        return existing[0]['id']
    result = api.request("POST", path, {"displayName": name, "definition": pipeline_definition})
    if not result.get('id'):
        matches = [x for x in api.list_all(path) if x.get('displayName') == name]
        if not matches:
            raise ValueError('Pipeline operation succeeded but item is not listed yet')
        result = matches[0]
    print(f"CREATE pipeline {name}: {result['id']}")
    return result['id']
