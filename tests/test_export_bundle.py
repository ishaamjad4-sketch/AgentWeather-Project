import json
import tempfile
import unittest
from pathlib import Path

from src.export_bundle import export_bundle


class ExportBundleTests(unittest.TestCase):
    def test_refuses_old_run_and_exports_new_one(self):
        with tempfile.TemporaryDirectory() as folder:
            registry, bundle = Path(folder) / "registry", Path(folder) / "bundle"
            run = registry / "runs" / "r1"
            run.mkdir(parents=True)
            bundle.mkdir()
            (registry / "current.json").write_text('{"run_id": "r1"}')
            (run / "manifest.json").write_text('{"metrics": {"aqi": {}}}')
            with self.assertRaises(ValueError):
                export_bundle(registry, bundle)
            (run / "manifest.json").write_text(
                json.dumps({"protocol_version": 2, "metrics": {"aqi": {"test_scores": {}}}}))
            self.assertEqual(export_bundle(registry, bundle), "r1")
            self.assertTrue((bundle / "runs" / "r1" / "manifest.json").is_file())
