"""Provision three Fabric ALM deployment pipelines and assign DEV/TEST/PROD workspaces.

Run from repository root:
  python src/deployment_pipelines.py --config-dir config --plan
  python src/deployment_pipelines.py --config-dir config --apply

No content promotion, deletions, or changes to notebook definitions are performed.
"""
import argparse
import json
import logging
import re
import time
from pathlib import Path
from uuid import UUID

LOG = logging.getLogger('fabric_deployment_pipelines')
BASE = 'https://api.fabric.microsoft.com/v1'
LAYERS = ('bronze', 'silver', 'gold')
ENVIRONMENTS = ('dev', 'test', 'prod')
STAGE_NAMES = {'dev': 'Development', 'test': 'Test', 'prod': 'Production'}


class DeploymentError(RuntimeError):
    pass


def workspace_name(config, layer):
    """Match existing topology.py naming without requiring workspace GUIDs."""
    prefix = f"{config['workspace_prefix']}_{config['environment']}"
    if config['topology'] == 'layer_workspaces':
        return f'{prefix}_{layer}'
    return prefix


def load_configs(directory):
    """Read all environments and refuse mismatched topology/client settings."""
    configs = {}
    for env in ENVIRONMENTS:
        path = directory / f'{env}.json'
        config = json.loads(path.read_text(encoding='utf-8'))
        for key in ('workspace_prefix', 'topology', 'capacity_id'):
            if not config.get(key):
                raise DeploymentError(f'{path}: missing {key}')
        if config.get('environment') != env:
            raise DeploymentError(f'{path}: environment must equal {env}')
        if config['topology'] != 'layer_workspaces':
            raise DeploymentError('Three ALM pipelines require topology=layer_workspaces')
        try:
            UUID(config['capacity_id'])
        except ValueError as exc:
            raise DeploymentError(f'{path}: invalid capacity_id') from exc
        configs[env] = config
    if len({c['workspace_prefix'] for c in configs.values()}) != 1:
        raise DeploymentError('workspace_prefix must match in dev/test/prod')
    return configs


def pipeline_name(prefix, layer):
    return f'{prefix}_{layer}_deployment'


def unique_by_name(items, name, kind):
    found = [item for item in items if item.get('displayName', '').casefold() == name.casefold()]
    if len(found) > 1:
        raise DeploymentError(f'Multiple {kind} resources named {name}')
    return found[0] if found else None


class FabricAPI:
    def __init__(self):
        import requests
        from azure.identity import AzureCliCredential
        # Codespaces/local az login only; avoids noisy IMDS probing.
        self.credential = AzureCliCredential()
        self.session = requests.Session()

    def call(self, method, path, body=None, params=None):
        if not path.startswith('/') or path.startswith('//'):
            raise DeploymentError('Only relative Fabric API paths are permitted')
        for attempt in range(6):
            token = self.credential.get_token('https://api.fabric.microsoft.com/.default').token
            response = self.session.request(method, BASE + path, json=body, params=params,
                headers={'Authorization': f'Bearer {token}'}, timeout=60)
            if response.status_code in (429, 500, 502, 503, 504) and attempt < 5:
                raw = response.headers.get('Retry-After', str(min(2 ** attempt, 30)))
                delay = min(int(raw) if raw.isdigit() else 5, 60)
                LOG.warning('HTTP %s, retrying in %ss', response.status_code, delay)
                time.sleep(delay)
                continue
            if not response.ok:
                raise DeploymentError(f'{method} {path}: HTTP {response.status_code}: {response.text[:800]}')
            return response.json() if response.content else {}
        raise DeploymentError('Fabric API retry limit exceeded')

    def list_all(self, path):
        results, token = [], None
        while True:
            page = self.call('GET', path, params={'continuationToken': token} if token else None)
            results.extend(page.get('value', []))
            token = page.get('continuationToken')
            if not token:
                return results


def ensure_workspace(api, name, capacity):
    existing = unique_by_name(api.list_all('/workspaces'), name, 'workspace')
    if existing:
        LOG.info('REUSE workspace %s (%s)', name, existing['id'])
        return existing['id']
    result = api.call('POST', '/workspaces', {'displayName': name, 'capacityId': capacity})
    LOG.info('CREATE workspace %s (%s)', name, result['id'])
    return result['id']


def ensure_pipeline(api, name):
    existing = unique_by_name(api.list_all('/deploymentPipelines'), name, 'deployment pipeline')
    if existing:
        LOG.info('REUSE deployment pipeline %s (%s)', name, existing['id'])
        return existing['id']
    body = {'displayName': name, 'description': 'Fabric Medallion layer promotion DEV to TEST to PROD',
        'stages': [{'displayName': STAGE_NAMES[env], 'isPublic': False} for env in ENVIRONMENTS]}
    result = api.call('POST', '/deploymentPipelines', body)
    LOG.info('CREATE deployment pipeline %s (%s)', name, result['id'])
    return result['id']


def assign_stages(api, pipeline_id, desired):
    """Never reassign a stage or steal a workspace from another pipeline."""
    stages = api.list_all(f'/deploymentPipelines/{pipeline_id}/stages')
    if len(stages) != 3 or {s.get('displayName') for s in stages} != set(STAGE_NAMES.values()):
        raise DeploymentError(f'Pipeline {pipeline_id} has unexpected stages; refusing modification')
    for env in ENVIRONMENTS:
        stage = next(s for s in stages if s['displayName'] == STAGE_NAMES[env])
        target = desired[env]
        assigned = stage.get('workspaceId')
        if assigned == target:
            LOG.info('REUSE stage %s -> %s', STAGE_NAMES[env], target)
            continue
        if assigned:
            raise DeploymentError(f'Stage {STAGE_NAMES[env]} already assigned to {assigned}; refusing reassignment')
        api.call('POST', f'/deploymentPipelines/{pipeline_id}/stages/{stage["id"]}/assignWorkspace',
                 {'workspaceId': target})
        LOG.info('ASSIGN stage %s -> %s', STAGE_NAMES[env], target)


def provision(api, configs):
    """Provision nine named workspaces, three ALM pipelines, and nine assignments."""
    prefix = configs['dev']['workspace_prefix']
    workspaces = {}
    for layer in LAYERS:
        workspaces[layer] = {}
        for env in ENVIRONMENTS:
            cfg = configs[env]
            name = workspace_name(cfg, layer)
            workspaces[layer][env] = ensure_workspace(api, name, cfg['capacity_id'])
    for layer in LAYERS:
        pid = ensure_pipeline(api, pipeline_name(prefix, layer))
        assign_stages(api, pid, workspaces[layer])
    LOG.info('Complete. No content promoted. TEST/PROD workspaces may be empty.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config-dir', type=Path, default=Path('config'))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--plan', action='store_true')
    group.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    configs = load_configs(args.config_dir)
    if args.plan:
        for layer in LAYERS:
            print(pipeline_name(configs['dev']['workspace_prefix'], layer))
            for env in ENVIRONMENTS:
                print(f'  {STAGE_NAMES[env]}: {workspace_name(configs[env], layer)}')
        print('PLAN ONLY. No API calls or changes.')
        return
    provision(FabricAPI(), configs)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    try:
        main()
    except (DeploymentError, OSError, KeyError, ValueError) as exc:
        LOG.error('Deployment pipeline setup failed: %s', exc)
        raise SystemExit(1)
