# Testing the Fabric Medallion Framework

This directory contains **offline Python unit tests** for deployment configuration, workspace topology, generated pipeline definitions, logging injection, and optional development templates. The tests do **not** connect to Microsoft Fabric or require a running Spark cluster.

## Quick start

From the repository root, with Python 3.10+:

```bash
python -m unittest discover -s tests -v
```

No Fabric capacity, Azure login, service principal, or secrets are required for this offline suite. The watermark tests mock Spark and Delta imports and operations.

### Run one test module

```bash
python -m unittest discover -s tests -p 'test_configuration_loader_unit.py' -v
python -m unittest discover -s tests -p 'test_watermark_manager_unit.py' -v
```

### Run in CI

- **GitHub Actions:** `.github/workflows/validate.yml` runs the suite on pull requests and pushes to `main`.
- **Azure DevOps:** `azure-pipelines.yml` runs the suite before its deployment task.
- A failing assertion or import error causes a nonzero process exit code and should block deployment.

## Test inventory

| File | Coverage |
|---|---|
| `test_configuration_loader_unit.py` | Valid JSON, required fields, invalid environment/identifiers, batch size boundaries, unknown fields, mocked OneLake loading |
| `test_watermark_manager_unit.py` | New/existing Delta table handling, default/existing watermark, duplicate keys, UTC normalization, merge invocation, invalid timestamps |
| `test_topology.py` | Single-workspace and layer-workspace mapping, capacity validation, pipeline activity ordering |
| `test_logging.py` | Logging configuration, source syntax and injected notebook logging |
| `test_templates.py` | Python syntax and environment configuration structure |
| `test_optional_templates.py` | Optional template syntax and basic configuration checks |

## Expected results

A successful run ends with output similar to:

```text
Ran 24 tests in ...s

OK
```

The test count may increase as the repository grows. `FAILED` or `ERROR` indicates a problem. The process must exit with code 0 before promotion.

## How mocks work

The watermark tests replace `spark`, `DeltaTable`, and required PySpark imports with test doubles. They check that the template issues the intended operations and passes expected values. **They do not prove that Fabric accepts the operation or that a Delta transaction succeeds.**

The configuration loader tests use ordinary Python values and a mocked `notebookutils.fs.head()` response. No OneLake file is read.

## Adding tests for a new notebook

1. Create `tests/test_<feature>.py` with a `unittest.TestCase` class.
2. Test pure parsing and validation functions directly.
3. Mock Fabric REST calls, Spark sessions, Delta tables, and NotebookUtils at the boundary.
4. Cover success, missing data, invalid inputs, retries, and failure paths.
5. Run the complete suite before opening a pull request.

Example:

```python
import unittest

class ExampleTests(unittest.TestCase):
    def test_expected_value(self):
        self.assertEqual(2 + 2, 4)

if __name__ == '__main__':
    unittest.main()
```

## Integration tests to add later

Run these **only in a dedicated Fabric development workspace**, not in production:

1. Provision a test operations Lakehouse and run `00_ops_bootstrap`.
2. Verify `ops_runs`, `ops_events`, `ops_errors`, and `ops_metrics` exist and are readable.
3. Initialize `ops_watermarks`, commit a UTC watermark, and verify its stored value.
4. Re-run with an older watermark and confirm the value does not regress.
5. Run Bronze, Silver, Gold and inspect row counts and logging records.
6. Test a deliberate notebook failure and confirm the pipeline fails and logs an error.
7. Test cross-workspace permissions under the actual deployment and execution identities.
8. Test overlapping runs before relying on watermarks in production; the starter has no distributed lock.

**Safety:** The sample medallion notebooks overwrite demo Delta paths. Never run them against real production tables. Do not put credentials, tokens, personal data, or raw customer payloads in test fixtures or logs.

## Troubleshooting

- **`ModuleNotFoundError`**: Run from the repository root. The offline suite should not need `pyspark`; only deployment execution needs packages from `requirements.txt`.
- **Import or syntax failure**: Check the named test/module and Python version (3.10+).
- **Unexpected watermark result**: Check timezone-aware ISO-8601 timestamps and whether the table is mocked or real.
- **CI passes but Fabric fails**: Offline tests cannot validate tenant settings, capacity assignment, service principal permissions, OneLake access, or REST API runtime behavior. Inspect Fabric deployment logs and Monitor hub.
