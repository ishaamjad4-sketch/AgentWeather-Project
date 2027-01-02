"""Alert the team about drift by opening a GitHub issue."""
import os
from datetime import datetime, timezone

import requests

from src.monitoring import append_log

TITLE = "Drift alert: retraining requested"


def notify_drift(events: list[dict]) -> str:
    """Open one issue per unresolved drift episode. Never stops the workflow."""
    token, repository = os.getenv("GITHUB_TOKEN"), os.getenv("GITHUB_REPOSITORY")
    if not token or not repository:
        return "not_configured"
    url = f"https://api.github.com/repos/{repository}/issues"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    try:
        response = requests.get(url, headers=headers, params={"state": "open", "per_page": 100}, timeout=30)
        response.raise_for_status()
        if any(issue.get("title") == TITLE for issue in response.json()):
            return "already_open"
        lines = [f"- {e['metric']}: {e['type']} score {e['score']:.2f}, threshold {e['threshold']}"
                 for e in events if e.get("action") == "retrain_requested"]
        body = "The Drift Agent requested retraining.\n\n" + "\n".join(lines)
        requests.post(url, headers=headers, json={"title": TITLE, "body": body},
                      timeout=30).raise_for_status()
        return "issue_opened"
    except requests.RequestException as error:
        append_log("failure_log.jsonl", {"time": datetime.now(timezone.utc).isoformat(),
                                         "agent": "drift_notification", "error": type(error).__name__})
        return "failed"
