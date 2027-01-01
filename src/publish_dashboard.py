"""Refresh the committed dashboard evidence at most about once a day."""
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.publish_aqi_snapshot import export_snapshot


def is_stale(path: Path, key: str, hours: int = 20) -> bool:
    try:
        stamp = datetime.fromisoformat(json.loads(path.read_text(encoding="utf-8"))[key])
    except (OSError, KeyError, TypeError, ValueError):
        return True
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - stamp > timedelta(hours=hours)


def publish_agent(source: Path, destination: Path) -> bool:
    if not source.is_file() or not is_stale(destination, "completed_at"):
        return False
    state = json.loads(source.read_text(encoding="utf-8"))
    if not state.get("completed_at"):
        return False
    destination.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=["aqi", "agent"])
    args = parser.parse_args()
    if args.target == "agent":
        publish_agent(Path("data/agent_state.json"), Path("data/dashboard_evidence/agent_snapshot.json"))
    elif is_stale(Path("dashboard/aqi_evidence/status.json"), "published_at"):
        export_snapshot(Path("data/aqi_prospective"), Path("dashboard/aqi_evidence"), "GitHub Actions")


if __name__ == "__main__":
    main()
