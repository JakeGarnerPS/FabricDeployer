import ast
import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'notebooks/optional'))
import importlib.util
path = ROOT / 'notebooks/optional/05_configuration_loader_template.py'
spec = importlib.util.spec_from_file_location('config_template', path)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
load_config_json = module.load_config_json

class OptionalTemplateTests(unittest.TestCase):
    def test_all_templates_parse(self):
        for path in (ROOT / 'notebooks/optional').glob('*.py'):
            with self.subTest(path=path.name): ast.parse(path.read_text())
    def test_config_validation(self):
        good = '{"client":"contoso","environment":"dev","source_name":"sales","source_path":"Files/raw","target_path":"Tables/bronze","primary_key":"id","watermark_column":"modified_at"}'
        self.assertEqual(load_config_json(good).batch_size, 10000)
        with self.assertRaises(ValueError): load_config_json(good.replace('"dev"','"unknown"'))
        with self.assertRaises(ValueError): load_config_json(good.replace('"id"','"bad column"'))

if __name__ == '__main__': unittest.main()
