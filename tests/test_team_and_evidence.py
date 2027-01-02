import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from src.notify_team import TITLE, notify_drift
from src.publish_dashboard import publish_agent

EVENTS = [{"metric": "aqi", "type": "model", "score": 1.8, "threshold": 1.5, "action": "retrain_requested"}]


class NotificationTests(unittest.TestCase):
    @patch.dict(os.environ, {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "a/b"})
    @patch("src.notify_team.requests")
    def test_opens_one_issue(self, requests):
        requests.get.return_value.json.return_value = []
        self.assertEqual(notify_drift(EVENTS), "issue_opened")
        requests.get.return_value.json.return_value = [{"title": TITLE}]
        self.assertEqual(notify_drift(EVENTS), "already_open")
        self.assertEqual(requests.post.call_count, 1)

    def test_snapshot_carries_failures_without_prompts(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "agent_state.json"
            source.write_text(json.dumps({"completed_at": datetime.now(timezone.utc).isoformat()}))
            (Path(folder) / "agent_calls.jsonl").write_text(
                json.dumps({"agent": "a", "status": "failed", "prompt": "secret prompt"}) + "\n")
            target = Path(folder) / "snapshot.json"
            publish_agent(source, target)
            self.assertNotIn("secret prompt", target.read_text())
            self.assertEqual(json.loads(target.read_text())["call_totals"]["calls"], 1)
