import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import pandas as pd

from src.cloud_runner import METRICS, _write_group, push_features
from src.managed_writes import write_frame


class ManagedWritesTests(unittest.TestCase):
    def test_live_features_keep_schema_without_future_labels(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "live.csv"
            pd.DataFrame({
                "timestamp": ["2026-12-29 10:00:00"],
                "temperature_2m": [12.0],
                "target_temperature_2m_h24": [99.0],
            }).to_csv(path, index=False)
            with patch("src.cloud_runner._write_group") as write:
                push_features(object(), "live", path, include_targets=False)
            frame = write.call_args.args[1]
            targets = [f"target_{source}_h24" for source in METRICS.values()]
            self.assertTrue(frame[targets].isna().all().all())
            self.assertEqual(frame["temperature_2m"].iloc[0], 12.0)

    def test_routes_cloud_writes_to_managed_job(self):
        with patch.dict("os.environ", {"AGENTWEATHER_MANAGED_WRITES": "1"}), patch(
            "src.managed_writes.write_frame"
        ) as write:
            _write_group(object(), pd.DataFrame({"id": [1]}), name="history",
                         primary_key=["id"], event_time="id", description="History")
        write.assert_called_once()

    def test_waits_for_successful_job(self):
        project = Mock()
        project.get_job_api.return_value.get_job.return_value.run.return_value.success = True
        write_frame(project, pd.DataFrame({"id": [1]}), name="history",
                    primary_key=["id"], event_time="id", description="History")
        job = project.get_job_api.return_value.get_job.return_value
        self.assertTrue(job.run.call_args.kwargs["await_termination"])
        self.assertIn("--stage", job.run.call_args.kwargs["args"])

    def test_failed_job_is_reported(self):
        project = Mock()
        project.get_job_api.return_value.get_job.return_value.run.return_value.success = False
        with self.assertRaises(RuntimeError):
            write_frame(project, pd.DataFrame({"id": [1]}), name="history",
                        primary_key=["id"], event_time="id", description="History")
