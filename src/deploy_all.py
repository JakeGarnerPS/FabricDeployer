"""Single entry point for Fabric workspaces, items and ALM deployment pipelines.

Run from the repository root:
  python src/deploy_all.py --plan
  python src/deploy_all.py --apply

Calls the existing deploy.py for DEV, TEST and PROD in order, then creates
or reuses Fabric Deployment Pipelines and assigns their three stages.
It never triggers ALM content promotion.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ENVIRONMENTS = ('dev', 'test', 'prod')


def validate(root, config_dir):
    """Fail before making changes if any prerequisite file/config is missing."""
    required_scripts = (root / 'src' / 'deploy.py', root / 'src' / 'deployment_pipelines.py')
    for path in required_scripts:
        if not path.is_file():
            raise ValueError(f'Missing script: {path}')
    configs = {}
    for env in ENVIRONMENTS:
        path = config_dir / f'{env}.json'
        if not path.is_file():
            raise ValueError(f'Missing environment configuration: {path}')
        cfg = json.loads(path.read_text(encoding='utf-8'))
        if cfg.get('environment') != env:
            raise ValueError(f'{path}: environment must be {env}')
        if cfg.get('topology') != 'layer_workspaces':
            raise ValueError(f'{path}: expected layer_workspaces topology')
        if not cfg.get('capacity_id') or not cfg.get('workspace_prefix'):
            raise ValueError(f'{path}: capacity_id and workspace_prefix are required')
        configs[env] = cfg
    if len({c['workspace_prefix'] for c in configs.values()}) != 1:
        raise ValueError('workspace_prefix must match across all environments')
    return configs


def commands(root, config_dir, apply):
    """Build subprocess arguments without shell interpolation."""
    cmd = []
    for env in ENVIRONMENTS:
        cmd.append([sys.executable, str(root / 'src' / 'deploy.py'),
                    '--config', str(config_dir / f'{env}.json'),
                    *([] if apply else ['--plan'])])
    cmd.append([sys.executable, str(root / 'src' / 'deployment_pipelines.py'),
                '--config-dir', str(config_dir), '--apply' if apply else '--plan'])
    return cmd


def execute(cmds, root, runner=subprocess.run):
    """Stop on the first failure so ALM stages aren't assigned prematurely."""
    for index, command in enumerate(cmds, start=1):
        print(f'[{index}/{len(cmds)}] Running: {" ".join(command)}', flush=True)
        result = runner(command, cwd=root, check=False)
        if result.returncode != 0:
            raise RuntimeError(f'Step {index} failed with exit code {result.returncode}; stopping')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--plan', action='store_true', help='Preview all four steps; no API mutations')
    group.add_argument('--apply', action='store_true', help='Create/update resources in all three environments')
    parser.add_argument('--config-dir', default='config', help='Config directory relative to repository root')
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    config_dir = (root / args.config_dir).resolve()
    # Ensure the config path remains within the checked-out repository.
    if not config_dir.is_relative_to(root):
        parser.error('Configuration directory must be inside the repository')
    try:
        validate(root, config_dir)
        execute(commands(root, config_dir, args.apply), root)
    except (ValueError, OSError, RuntimeError, json.JSONDecodeError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1
    print('Complete. Deployment pipelines created/assigned; no content promotion performed.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
