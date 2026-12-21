"""Watermark unit tests using Spark/Delta doubles; no Fabric runtime required."""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

PATH = Path(__file__).resolve().parents[1] / 'notebooks/optional/06_watermark_manager_template.py'

# Install minimal import stubs only while loading the optional notebook source.
# All data access is mocked in tests; no Spark cluster is started.
class FakeType:
    def __init__(self, *args): self.args = args

class WatermarkUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fake_delta = types.ModuleType('delta')
        fake_delta_tables = types.ModuleType('delta.tables')
        fake_delta_tables.DeltaTable = MagicMock()
        fake_pyspark = types.ModuleType('pyspark')
        fake_sql = types.ModuleType('pyspark.sql')
        fake_types = types.ModuleType('pyspark.sql.types')
        for name in ('StructType', 'StructField', 'StringType', 'TimestampType'):
            setattr(fake_types, name, FakeType)
        fake_sql.types = fake_types
        fake_pyspark.sql = fake_sql
        modules = {'delta': fake_delta, 'delta.tables': fake_delta_tables,
                   'pyspark': fake_pyspark, 'pyspark.sql': fake_sql,
                   'pyspark.sql.types': fake_types}
        with patch.dict(sys.modules, modules):
            spec = importlib.util.spec_from_file_location('watermark_under_test', PATH)
            cls.module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cls.module)

    def setUp(self):
        self.m = self.module
        self.m.spark = MagicMock()
        self.m.DeltaTable = MagicMock()
        # Stub PySpark imports used lazily by read_watermark.
        fake_sql = types.ModuleType('pyspark.sql')
        fake_functions = types.ModuleType('pyspark.sql.functions')
        fake_functions.col = lambda _: MagicMock()
        fake_sql.functions = fake_functions
        self._module_patch = patch.dict(sys.modules, {'pyspark': types.ModuleType('pyspark'), 'pyspark.sql': fake_sql, 'pyspark.sql.functions': fake_functions})
        self._module_patch.start()
        self.addCleanup(self._module_patch.stop)
        self.path = 'abfss://workspace@onelake.dfs.fabric.microsoft.com/lakehouse/Tables/ops_watermarks'

    def test_create_table_if_missing(self):
        self.m.DeltaTable.isDeltaTable.return_value = False
        self.m.ensure_watermark_table(self.path)
        self.m.spark.createDataFrame.assert_called_once()
        writer = self.m.spark.createDataFrame.return_value.write.format.return_value
        writer.mode.assert_called_once_with('errorifexists')
        writer.mode.return_value.save.assert_called_once_with(self.path)

    def test_existing_table_is_not_overwritten(self):
        self.m.DeltaTable.isDeltaTable.return_value = True
        self.m.ensure_watermark_table(self.path)
        self.m.spark.createDataFrame.assert_not_called()

    def test_missing_table_returns_default(self):
        self.m.DeltaTable.isDeltaTable.return_value = False
        self.assertEqual(self.m.read_watermark(self.path, 'contoso', 'dev', 'sales', '1900-01-01T00:00:00Z'),
                         '1900-01-01T00:00:00Z')

    def test_existing_watermark_and_duplicate_detection(self):
        self.m.DeltaTable.isDeltaTable.return_value = True
        # Provide a fake functions module for filter predicate building.
        functions = types.ModuleType('pyspark.sql.functions')
        functions.col = lambda _: MagicMock()
        with patch.dict(sys.modules, {'pyspark.sql.functions': functions}):
            collector = self.m.spark.read.format.return_value.load.return_value.where.return_value.select.return_value.limit.return_value.collect
            collector.return_value = [{'watermark_value': '2026-01-01T00:00:00Z'}]
            self.assertEqual(self.m.read_watermark(self.path, 'contoso', 'dev', 'sales'), '2026-01-01T00:00:00Z')
            collector.return_value = [{'watermark_value': 'a'}, {'watermark_value': 'b'}]
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                self.m.read_watermark(self.path, 'contoso', 'dev', 'sales')

    def test_commit_normalizes_timezone_and_merges(self):
        with patch.object(self.m, 'ensure_watermark_table') as bootstrap:
            result = self.m.commit_watermark(self.path, 'contoso', 'dev', 'sales',
                                             '2026-01-01T01:00:00+01:00', 'run-1')
        self.assertEqual(result, '2026-01-01T00:00:00Z')
        bootstrap.assert_called_once_with(self.path)
        row = self.m.spark.createDataFrame.call_args.args[0][0]
        self.assertEqual(row[3], '2026-01-01T00:00:00Z')
        self.m.DeltaTable.forPath.assert_called_once_with(self.m.spark, self.path)
        merge = self.m.DeltaTable.forPath.return_value.alias.return_value.merge
        merge.assert_called_once()
        merge.return_value.whenMatchedUpdate.return_value.whenNotMatchedInsertAll.return_value.execute.assert_called_once()

    def test_commit_rejects_naive_and_invalid_timestamp(self):
        for value in ('2026-01-01T00:00:00', 'not-a-date'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.m.commit_watermark(self.path, 'contoso', 'dev', 'sales', value, 'run-1')
        self.m.spark.createDataFrame.assert_not_called()

if __name__ == '__main__': unittest.main()
