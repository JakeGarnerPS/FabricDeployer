"""Unit tests for the optional configuration loader, with no Fabric dependency."""
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / 'notebooks/optional/05_configuration_loader_template.py'
spec = importlib.util.spec_from_file_location('config_loader_under_test', PATH)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

GOOD = {
    'client': 'contoso', 'environment': 'dev', 'source_name': 'sales',
    'source_path': 'Files/raw/sales', 'target_path': 'Tables/bronze_sales',
    'primary_key': 'order_id', 'watermark_column': 'modified_at'
}

class ConfigLoaderUnitTests(unittest.TestCase):
    def test_valid_defaults_and_immutability(self):
        result = module.load_config_json(json.dumps(GOOD))
        self.assertEqual(result.batch_size, 10000)
        self.assertEqual(result.source_name, 'sales')
        with self.assertRaises(Exception): result.client = 'changed'

    def test_valid_explicit_batch_size(self):
        data = {**GOOD, 'batch_size': 500}
        self.assertEqual(module.load_config_json(json.dumps(data)).batch_size, 500)

    def test_missing_and_empty_required_fields(self):
        for value in (None, '', '   '):
            data = {**GOOD, 'source_path': value}
            with self.subTest(value=value), self.assertRaises(ValueError):
                module.load_config_json(json.dumps(data))

    def test_invalid_environment_and_identifier(self):
        for change in ({'environment': 'stage'}, {'primary_key': 'bad column'},
                       {'watermark_column': 'last-modified'}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                module.load_config_json(json.dumps({**GOOD, **change}))

    def test_invalid_batch_size(self):
        for value in (0, -1, 1000001, True, '100', 1.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                module.load_config_json(json.dumps({**GOOD, 'batch_size': value}))

    def test_rejects_unknown_keys_and_nonobject_json(self):
        with self.assertRaises(ValueError):
            module.load_config_json(json.dumps({**GOOD, 'client_secret': 'must-not-be-here'}))
        with self.assertRaises(ValueError): module.load_config_json('[]')
        with self.assertRaises(json.JSONDecodeError): module.load_config_json('{broken')

    def test_onelake_loader_uses_notebookutils(self):
        from unittest.mock import MagicMock
        mock = MagicMock()
        mock.fs.head.return_value = json.dumps(GOOD)
        with patch.object(module, 'notebookutils', mock, create=True):
            config = module.load_config_onelake('Files/config/client.json')
        self.assertEqual(config.environment, 'dev')
        mock.fs.head.assert_called_once_with('Files/config/client.json', 1024 * 1024)

if __name__ == '__main__': unittest.main()
