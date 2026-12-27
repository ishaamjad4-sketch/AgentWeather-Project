import json
import tempfile
import unittest
from pathlib import Path

from src.publish_aqi_snapshot import export_snapshot


class PublishSnapshotTests(unittest.TestCase):
    def test_exports_only_aggregate_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            source.mkdir()
            (source / "status.json").write_text(json.dumps({
                "forecast_rows": 48, "matched_rows": 2, "scored_origin_days": 1,
                "private_field": "excluded",
            }), encoding="utf-8")
            (source / "scores.csv").write_text(
                "model_id,lead,model,pairs,rmse,mae,r2,extra\nabc,all,persistence,2,3,2,0,excluded\n",
                encoding="utf-8",
            )
            destination = root / "published"
            export_snapshot(source, destination, "GitHub Actions")
            summary = json.loads((destination / "status.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["matched_rows"], 2)
            self.assertNotIn("private_field", summary)
            self.assertIn("published_at", summary)
            self.assertNotIn("excluded", (destination / "scores.csv").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
