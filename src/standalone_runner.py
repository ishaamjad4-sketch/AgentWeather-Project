"""Run scheduled forecasts without a cloud feature store."""
import argparse
import json
import shutil
from datetime import datetime, timezone

from src.config import BASE_DIR, DATA_DIR
from src.bootstrap_data import seed_history
from src.hourly_models import REGISTRY, train_hourly


def initialize():
    """Seed a fresh runner from the repository's existing model and history."""
    if not (REGISTRY / "current.json").exists():
        shutil.copytree(BASE_DIR / "dashboard" / "model_registry", REGISTRY, dirs_exist_ok=True)
    if not seed_history(DATA_DIR):
        raise FileNotFoundError("Bundled training history is missing.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["forecast", "train", "bootstrap"])
    args = parser.parse_args()
    initialize()
    if args.mode in {"forecast", "bootstrap"}:
        from workflow import run_workflow

        result = run_workflow()
        print(f"Forecast complete: {result['issued_at']}; alerts: {len(result['alerts'])}")
    request = DATA_DIR / "retraining_requested.json"
    pending = request.exists() and json.loads(request.read_text(encoding="utf-8")).get("status") == "pending"
    if args.mode == "train" or pending:
        from src.cloud_runner import refresh_history
        from src.monitoring import write_json

        trigger = json.loads(request.read_text(encoding="utf-8")) if pending else None
        refresh_history()
        candidate = train_hourly(DATA_DIR / "training_features.csv", REGISTRY)
        result = {
            "status": "completed",
            "time": datetime.now(timezone.utc).isoformat(),
            "candidate_run_id": candidate.name,
            "active_run_id": json.loads((REGISTRY / "current.json").read_text(encoding="utf-8"))["run_id"],
            "trigger": "drift" if trigger else "scheduled_or_manual",
        }
        if trigger:
            result.update({
                "request_time": trigger.get("time"),
                "previous_run_id": trigger.get("run_id"),
                "trigger_metrics": [event.get("metric") for event in trigger.get("events", [])
                                    if event.get("action") == "retrain_requested"],
            })
        write_json("retraining_requested.json", result)


if __name__ == "__main__":
    main()
