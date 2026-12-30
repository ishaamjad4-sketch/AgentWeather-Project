import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from src import cloud_runner


class CloudRecordTests(unittest.TestCase):
    def test_legacy_ledger_order_is_recovered_idempotently(self):
        legacy = {"issued_at": "20261221T130736634466Z", "run_id": "aqi",
                  "valid_time": "175.2", "metric": "2026-12-22T14:00:00",
                  "forecast": "2026-12-21T18:00:00"}
        expected = {"issued_at": "2026-12-21T18:00:00",
                    "run_id": "20261221T130736634466Z",
                    "valid_time": "2026-12-22T14:00:00", "metric": "aqi", "forecast": 175.2}
        restored = cloud_runner.normalize_ledger_record(legacy)
        self.assertEqual(restored, expected)
        self.assertEqual(cloud_runner.normalize_ledger_record(restored), expected)

    def test_unrecognized_ledger_record_is_unchanged(self):
        record = {"issued_at": "20261221T130736634466Z", "run_id": "aqi",
                  "valid_time": "invalid", "metric": "2026-12-22T14:00:00",
                  "forecast": "2026-12-21T18:00:00"}
        self.assertEqual(cloud_runner.normalize_ledger_record(record), record)

    def test_pull_records_coerces_forecast_types_and_drops_invalid_rows(self):
        from unittest.mock import Mock

        good = {"issued_at": "2026-12-30T10:00:00", "run_id": "20261230T100000000000Z",
                "valid_time": "2026-12-31T10:00:00", "metric": "temperature_c", "forecast": "12.5"}
        bad = dict(good, forecast="invalid")
        frame = pd.DataFrame([
            {"location_id": cloud_runner.LOCATION, "kind": "forecast_ledger",
             "event_time_ms": 1, "payload": json.dumps(good)},
            {"location_id": cloud_runner.LOCATION, "kind": "forecast_ledger",
             "event_time_ms": 2, "payload": json.dumps(bad)},
        ])
        project = Mock()
        project.get_feature_store.return_value.get_feature_group.return_value.read.return_value = frame
        with tempfile.TemporaryDirectory() as directory, patch.object(cloud_runner, "DATA_DIR", Path(directory)):
            cloud_runner.pull_records(project)
            restored = pd.read_csv(Path(directory) / "forecast_ledger.csv")
        self.assertEqual(len(restored), 1)
        self.assertEqual(restored["forecast"].dtype.kind, "f")
        self.assertAlmostEqual(restored["forecast"].iloc[0], 12.5)

    def test_compact_timestamp_is_preserved_in_record_event_time(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "drift_log.jsonl").write_text(
                json.dumps({"time": "20261221T130736634466Z", "action": "none"}) + "\n",
                encoding="utf-8",
            )
            with patch.object(cloud_runner, "DATA_DIR", root):
                rows = cloud_runner._record_rows()
            expected = int(pd.Timestamp("2026-12-21T13:07:36.634466Z").timestamp() * 1000)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["event_time_ms"], expected)
