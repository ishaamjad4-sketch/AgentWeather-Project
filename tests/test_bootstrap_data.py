import tempfile
import unittest
from pathlib import Path

from src.bootstrap_data import seed_history


class BootstrapHistoryTests(unittest.TestCase):
    def test_copies_bundled_history(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "air_backfill" / "training_features_air_backfill.csv"
            source.parent.mkdir()
            source.write_text("timestamp,us_aqi\n2026-01-01,42\n", encoding="utf-8")
            self.assertTrue(seed_history(root))
            self.assertEqual((root / "training_features.csv").read_bytes(), source.read_bytes())

    def test_preserves_existing_history(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            history = root / "training_features.csv"
            history.write_text("existing", encoding="utf-8")
            self.assertTrue(seed_history(root))
            self.assertEqual(history.read_text(encoding="utf-8"), "existing")

    def test_missing_bundle_allows_caller_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertFalse(seed_history(Path(directory)))


if __name__ == "__main__":
    unittest.main()
