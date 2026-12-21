"""Test both supported topologies and pipeline dependency graph without Fabric."""
import base64
import json
import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from topology import validate, workspace_names
from pipeline import definition

class TopologyTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((ROOT/'config/dev.json').read_text())
        self.config['capacity_id'] = '11111111-1111-1111-1111-111111111111'
    def test_single_workspace(self):
        validate(self.config)
        self.assertEqual(len(set(workspace_names(self.config).values())), 1)
    def test_layer_workspaces(self):
        self.config['topology'] = 'layer_workspaces'
        validate(self.config)
        self.assertEqual(len(set(workspace_names(self.config).values())), 3)
    def test_pipeline_order(self):
        ids = {x: x+'-id' for x in ('bronze','silver','gold')}
        result = definition(ids, ids)
        body = json.loads(base64.b64decode(result['parts'][0]['payload']))
        acts = body['properties']['activities']
        self.assertEqual([x['name'] for x in acts], ['run_bronze','run_silver','run_gold'])
        self.assertEqual(acts[2]['dependsOn'][0]['activity'], 'run_silver')
    def test_reject_invalid_capacity(self):
        self.config['capacity_id'] = 'REPLACE'
        with self.assertRaises(ValueError): validate(self.config)

if __name__ == '__main__': unittest.main()
