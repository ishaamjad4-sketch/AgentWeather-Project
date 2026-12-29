import unittest
from unittest.mock import Mock, patch

import pandas as pd

from src.cloud_runner import _write_group
from src.managed_writes import write_frame


class ManagedWritesTests(unittest.TestCase):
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
