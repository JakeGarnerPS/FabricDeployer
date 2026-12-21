import ast
import json
import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from deploy import notebook_definition

class LoggingTests(unittest.TestCase):
    def test_helpers_syntax(self):
        for p in (ROOT/'notebooks').rglob('*.py'):
            if p.name.startswith('ops_'):
                continue  # These are source templates with injected helper placeholders.
            with self.subTest(path=p.name): ast.parse(p.read_text())
    def test_logging_injection(self):
        config = json.loads((ROOT/'config/dev.json').read_text())
        ids = {x: '11111111-1111-1111-1111-111111111111' for x in ('bronze','silver','gold')}
        result = notebook_definition('silver', ids, ids, config, (ids['bronze'], ids['bronze']))
        import base64
        nb = json.loads(base64.b64decode(result['parts'][0]['payload']))
        source = ''.join(nb['cells'][0]['source'])
        ast.parse(source)
        self.assertIn('log_error(_ops_run_id', source)
        self.assertIn('ops_runs', source)
    def test_logging_config(self):
        for env in ('dev','test','prod'):
            cfg = json.loads((ROOT/'config'/f'{env}.json').read_text())
            self.assertTrue(cfg['logging']['enabled'])

if __name__ == '__main__': unittest.main()
