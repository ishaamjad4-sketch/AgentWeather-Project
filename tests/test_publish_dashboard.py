import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from src.publish_dashboard import publish_agent


class DashboardPublicationTests(unittest.TestCase):
    def test_publishes_completed_state_over_old_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "state.json"
            target = Path(folder) / "snapshot.json"
            source.write_text(json.dumps({"completed_at": datetime.now(timezone.utc).isoformat(),
                                          "run_id": "new"}), encoding="utf-8")
            target.write_text('{"run_id": "old"}', encoding="utf-8")
            self.assertTrue(publish_agent(source, target))
            self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["run_id"], "new")
            self.assertFalse(publish_agent(source, target))

    def test_incomplete_state_is_not_published(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "state.json"
            target = Path(folder) / "snapshot.json"
            source.write_text('{"run_id": "unfinished"}', encoding="utf-8")
            self.assertFalse(publish_agent(source, target))
            self.assertFalse(target.exists())
