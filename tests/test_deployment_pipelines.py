"""Offline tests for Fabric ALM pipeline provisioning."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

SPEC = importlib.util.spec_from_file_location('alm', Path(__file__).resolve().parents[1] / 'src/deployment_pipelines.py')
alm = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(alm)


class ALMTests(unittest.TestCase):
    def test_workspace_naming(self):
        self.assertEqual(alm.workspace_name({'workspace_prefix': 'demo', 'environment': 'dev', 'topology': 'layer_workspaces'}, 'bronze'), 'demo_dev_bronze')

    def test_configuration_requires_three_environments(self):
        with tempfile.TemporaryDirectory() as d:
            for env in alm.ENVIRONMENTS:
                (Path(d) / f'{env}.json').write_text(json.dumps({'environment': env, 'topology': 'layer_workspaces', 'workspace_prefix': 'demo', 'capacity_id': '11111111-1111-1111-1111-111111111111'}))
            self.assertEqual(len(alm.load_configs(Path(d))), 3)
            (Path(d) / 'prod.json').unlink()
            with self.assertRaises(FileNotFoundError):
                alm.load_configs(Path(d))

    def test_reuse_pipeline(self):
        api = Mock()
        api.list_all.return_value = [{'id': 'existing', 'displayName': 'demo_bronze_deployment'}]
        self.assertEqual(alm.ensure_pipeline(api, 'demo_bronze_deployment'), 'existing')
        api.call.assert_not_called()

    def test_create_pipeline_with_three_stages(self):
        api = Mock()
        api.list_all.return_value = []
        api.call.return_value = {'id': 'created'}
        self.assertEqual(alm.ensure_pipeline(api, 'demo_bronze_deployment'), 'created')
        body = api.call.call_args.args[2]
        self.assertEqual([x['displayName'] for x in body['stages']], ['Development', 'Test', 'Production'])

    def test_assign_only_empty_stages(self):
        api = Mock()
        api.list_all.return_value = [
            {'id': 's1', 'displayName': 'Development', 'workspaceId': 'dev-id'},
            {'id': 's2', 'displayName': 'Test'},
            {'id': 's3', 'displayName': 'Production'}]
        alm.assign_stages(api, 'p1', {'dev': 'dev-id', 'test': 'test-id', 'prod': 'prod-id'})
        self.assertEqual(api.call.call_count, 2)
        self.assertEqual(api.call.call_args.args[2], {'workspaceId': 'prod-id'})

    def test_refuse_reassignment(self):
        api = Mock()
        api.list_all.return_value = [
            {'id': 's1', 'displayName': 'Development', 'workspaceId': 'wrong'},
            {'id': 's2', 'displayName': 'Test'},
            {'id': 's3', 'displayName': 'Production'}]
        with self.assertRaises(alm.DeploymentError):
            alm.assign_stages(api, 'p1', {'dev': 'dev-id', 'test': 'test-id', 'prod': 'prod-id'})
        api.call.assert_not_called()


if __name__ == '__main__':
    unittest.main()
