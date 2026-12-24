"""Offline tests for the single-entrypoint orchestration script."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

SPEC = importlib.util.spec_from_file_location('deploy_all', Path(__file__).resolve().parents[1] / 'src/deploy_all.py')
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class DeployAllTests(unittest.TestCase):
    def test_command_sequence_and_plan(self):
        root = Path('/repo')
        cmds = module.commands(root, root / 'config', apply=False)
        self.assertEqual(len(cmds), 4)
        self.assertIn('dev.json', cmds[0][3])
        self.assertIn('test.json', cmds[1][3])
        self.assertIn('prod.json', cmds[2][3])
        self.assertEqual(cmds[3][-1], '--plan')
        self.assertTrue(all('--plan' in c for c in cmds))

    def test_apply_sequence(self):
        cmds = module.commands(Path('/repo'), Path('/repo/config'), apply=True)
        self.assertEqual(cmds[-1][-1], '--apply')
        self.assertTrue(all('--plan' not in c for c in cmds))

    def test_fail_fast(self):
        runner = Mock(side_effect=[Mock(returncode=0), Mock(returncode=1)])
        with self.assertRaises(RuntimeError):
            module.execute([['one'], ['two'], ['three']], Path('/repo'), runner=runner)
        self.assertEqual(runner.call_count, 2)

    def test_validate_configs(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'src').mkdir()
            (root / 'config').mkdir()
            for script in ('deploy.py', 'deployment_pipelines.py'):
                (root / 'src' / script).write_text('')
            for env in module.ENVIRONMENTS:
                (root / 'config' / f'{env}.json').write_text(json.dumps({
                    'environment': env, 'topology': 'layer_workspaces',
                    'capacity_id': '11111111-1111-1111-1111-111111111111',
                    'workspace_prefix': 'demo'}))
            self.assertEqual(len(module.validate(root, root / 'config')), 3)
            (root / 'config' / 'prod.json').unlink()
            with self.assertRaises(ValueError):
                module.validate(root, root / 'config')


if __name__ == '__main__':
    unittest.main()
