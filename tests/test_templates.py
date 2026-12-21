"""Offline checks; run with python -m unittest discover -s tests."""
import ast
import json
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

class TemplateTests(unittest.TestCase):
    def test_python_syntax(self):
        for p in list((ROOT / "src").glob("*.py")) + list((ROOT / "notebooks").glob("*.py")):
            with self.subTest(file=p.name):
                ast.parse(p.read_text(encoding="utf-8"))
    def test_configs(self):
        for p in (ROOT / "config").glob("*.json"):
            with self.subTest(file=p.name):
                data = json.loads(p.read_text(encoding="utf-8"))
                self.assertEqual(set(data["lakehouses"]), {"bronze", "silver", "gold"})
                self.assertEqual(set(data["notebooks"]), {"bronze", "silver", "gold"})

if __name__ == "__main__":
    unittest.main()
