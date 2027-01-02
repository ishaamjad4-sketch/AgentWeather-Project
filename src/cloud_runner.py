"""Synchronize AgentWeather data and model runs with Hopsworks."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from src.config import CITY, DATA_DIR, LATITUDE, LONGITUDE, TIMEZONE
from src.historical_backfill import (
    AIR_VARIABLES, WEATHER_VARIABLES, build_training_frame, fetch_recent_air_history, fetch_weather_history,
)
from src.hourly_models import METRICS, REGISTRY, train_hourly


LOCATION = f"{CITY}:{LATITUDE:.4f}:{LONGITUDE:.4f}"
MODEL_NAME = "agentweather_hourly"  # Legacy registry, retained for recovery.
PROTOCOL_MODEL_NAME = "agentweather_hourly_v2"
HISTORY = "agentweather_history"
LIVE = "agentweather_live_features"
RECORDS = "agentweather_records"
CSV_RECORDS = {"forecast_ledger": "forecast_ledger.csv", "observations": "observations.csv",
               "provider_forecast_ledger": "provider_forecast_ledger.csv"}
JSONL_RECORDS = {"drift_log": "drift_log.jsonl", "agent_calls": "agent_calls.jsonl", "failure_log": "failure_log.jsonl"}
JSON_RECORDS = {"agent_state": "agent_state.json", "retraining_request": "retraining_requested.json"}


def connect():
    if not os.getenv("HOPSWORKS_API_KEY") or not os.getenv("HOPSWORKS_PROJECT"):
        raise RuntimeError("Set HOPSWORKS_API_KEY and HOPSWORKS_PROJECT before using cloud storage.")
    try:
        import hopsworks
    except ImportError as error:
        raise RuntimeError("Install requirements-cloud.txt to use Hopsworks.") from error
    return hopsworks.login(project=os.environ["HOPSWORKS_PROJECT"], api_key_value=os.environ["HOPSWORKS_API_KEY"], engine="python")


def _milliseconds(times: pd.Series) -> pd.Series:
    parsed = pd.to_datetime(times)
    if parsed.dt.tz is None:
        parsed = parsed.dt.tz_localize(TIMEZONE, ambiguous="raise", nonexistent="raise")
    utc = parsed.dt.tz_convert("UTC").astype("datetime64[ns, UTC]")
    return (utc.astype("int64") // 1_000_000).astype("int64")


def _local_times(milliseconds: pd.Series) -> pd.Series:
    return pd.to_datetime(milliseconds, unit="ms", utc=True).dt.tz_convert(TIMEZONE).dt.tz_localize(None)


def _write_group(project, frame, **spec) -> None:
    if os.getenv("AGENTWEATHER_MANAGED_WRITES") == "1":
        from src.managed_writes import write_frame

        write_frame(project, frame, **spec)
        return
    group = project.get_feature_store().get_or_create_feature_group(
        version=1, statistics_config=False, **spec
    )
    group.insert(frame, operation="upsert", wait=True)


def push_features(project, name: str, path: Path, include_targets: bool) -> None:
    if not path.exists():
        raise FileNotFoundError(path)
    frame = pd.read_csv(path)
    timestamps = _milliseconds(frame.pop("timestamp"))
    if not include_targets:
        frame = frame[[column for column in frame if not column.startswith(("target_", "power_")) and "_change_per_hour_" not in column]]
        # The existing live group shares the historical schema. Keep its
        # target columns null because future outcomes are not yet available.
        for source in METRICS.values():
            frame[f"target_{source}_h24"] = float("nan")
    # Keep a stable numeric schema across local and cloud pandas versions.
    for column in frame:
        frame[column] = pd.to_numeric(frame[column], errors="coerce").astype("float64")
    frame.insert(0, "timestamp_ms", timestamps)
    frame.insert(0, "location_id", LOCATION)
    _write_group(project, frame, name=name, primary_key=["location_id", "timestamp_ms"],
                 event_time="timestamp_ms", description="AgentWeather hourly features")


def pull_history(project) -> None:
    frame = project.get_feature_store().get_feature_group(HISTORY, version=1).read(dataframe_type="pandas")
    frame = frame[frame["location_id"] == LOCATION].copy()
    if frame.empty:
        raise RuntimeError("No historical features exist for this location. Bootstrap the store first.")
    frame["timestamp"] = _local_times(frame.pop("timestamp_ms"))
    frame = frame.drop(columns=["location_id"]).sort_values("timestamp")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    frame.to_csv(DATA_DIR / "training_features.csv", index=False)


def _record_rows() -> list[dict]:
    from src.monitoring import parse_utc_time

    records = []
    for kind, filename in CSV_RECORDS.items():
        path = DATA_DIR / filename
        if path.exists() and path.stat().st_size:
            records.extend((kind, item) for item in json.loads(pd.read_csv(path).to_json(orient="records", date_format="iso")))
    for kind, filename in JSONL_RECORDS.items():
        path = DATA_DIR / filename
        if path.exists():
            records.extend((kind, json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    for kind, filename in JSON_RECORDS.items():
        path = DATA_DIR / filename
        if path.exists():
            records.append((kind, json.loads(path.read_text(encoding="utf-8"))))
    rows = []
    for kind, record in records:
        payload = json.dumps(record, sort_keys=True, ensure_ascii=False, allow_nan=False)
        record_id = hashlib.sha256(f"{LOCATION}|{kind}|{payload}".encode()).hexdigest()
        stamp = record.get("time") or record.get("issued_at") or record.get("timestamp") or pd.Timestamp.now(tz="UTC").isoformat()
        moment = parse_utc_time(stamp)
        rows.append({"record_id": record_id, "location_id": LOCATION, "kind": kind,
                     "event_time_ms": int(moment.timestamp() * 1000), "payload": payload})
    return rows


def push_records(project) -> None:
    rows = _record_rows()
    if not rows:
        return
    _write_group(project, pd.DataFrame(rows), name=RECORDS, primary_key=["record_id"],
                 event_time="event_time_ms", description="Forecast ledger, observations and agent logs")


def normalize_ledger_record(record: dict) -> dict:
    """Recover the legacy CSV column order when its field types identify it."""
    from src.monitoring import parse_utc_time

    run_id = record.get("issued_at")
    metric = record.get("run_id")
    if not (isinstance(run_id, str) and len(run_id) == 22 and run_id[8] == "T"
            and run_id.endswith("Z") and isinstance(metric, str) and metric in METRICS):
        return record
    try:
        parse_utc_time(run_id)
        valid_time = record["metric"]
        issued_at = record["forecast"]
        if not isinstance(valid_time, str) or not isinstance(issued_at, str):
            return record
        if pd.isna(parse_utc_time(valid_time)) or pd.isna(parse_utc_time(issued_at)):
            return record
        forecast = float(record["valid_time"])
        if not pd.notna(forecast):
            return record
    except (KeyError, ValueError, TypeError, OverflowError):
        return record
    return {"issued_at": issued_at, "run_id": run_id, "valid_time": valid_time,
            "metric": metric, "forecast": forecast}


def pull_records(project) -> None:
    frame = project.get_feature_store().get_feature_group(RECORDS, version=1).read(dataframe_type="pandas")
    frame = frame[frame["location_id"] == LOCATION].sort_values("event_time_ms")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for kind, rows in frame.groupby("kind"):
        records = [json.loads(payload) for payload in rows["payload"]]
        if kind in CSV_RECORDS:
            if kind == "forecast_ledger":
                records = [normalize_ledger_record(record) for record in records]
            restored = pd.DataFrame(records)
            if kind == "forecast_ledger":
                restored["forecast"] = pd.to_numeric(restored["forecast"], errors="coerce").replace(
                    [float("inf"), float("-inf")], float("nan")
                )
                restored = restored.dropna(
                    subset=["issued_at", "run_id", "valid_time", "metric", "forecast"]
                ).drop_duplicates(["issued_at", "run_id", "valid_time", "metric"], keep="last")
            restored.to_csv(DATA_DIR / CSV_RECORDS[kind], index=False)
        elif kind in JSONL_RECORDS:
            (DATA_DIR / JSONL_RECORDS[kind]).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
        elif kind in JSON_RECORDS:
            (DATA_DIR / JSON_RECORDS[kind]).write_text(json.dumps(records[-1], ensure_ascii=False, indent=2), encoding="utf-8")
            if kind == "agent_state" and records[-1].get("forecast"):
                pd.DataFrame(records[-1]["forecast"]).to_csv(DATA_DIR / "hourly_forecast.csv", index=False)


def _relative_score(run_dir: Path) -> float:
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    scores = pd.read_csv(run_dir / "validation_metrics.csv")
    ratios = []
    for metric, selected in manifest["metrics"].items():
        key = "brier" if metric == "rain_probability" else "rmse"
        baseline = scores[(scores["metric"] == metric) & (scores["model"] == "naive_24h") & (scores["lead_hours"] == "all")]
        if not baseline.empty and float(baseline.iloc[0][key]) > 0:
            ratios.append(float(selected["scores"][key]) / float(baseline.iloc[0][key]))
    if not ratios:
        raise ValueError("The model run has no comparable validation scores.")
    return sum(ratios) / len(ratios)


def publish_run(project) -> bool:
    pointer = json.loads((REGISTRY / "current.json").read_text(encoding="utf-8"))
    run_dir = REGISTRY / "runs" / pointer["run_id"]
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("protocol_version") != 2:
        print("Legacy model not published to the new protocol registry.")
        return False
    score = _relative_score(run_dir)
    order = datetime.strptime(pointer["run_id"], "%Y%m%dT%H%M%S%fZ").replace(tzinfo=timezone.utc).timestamp()
    registry = project.get_model_registry()
    first = registry.get_model(PROTOCOL_MODEL_NAME, version=1)
    if first is not None:
        best = registry.get_best_model(PROTOCOL_MODEL_NAME, metric="publication_order", direction="max")
        if best is not None and float(best.training_metrics["publication_order"]) >= order:
            print("This run or a newer promoted run is already registered.")
            return False
    # Local promotion compares only fresh observations against the incumbent.
    # Never compare validation scores from incompatible training protocols.
    model = registry.python.create_model(PROTOCOL_MODEL_NAME,
        metrics={"relative_validation_error": score, "publication_order": order},
        description=f"AgentWeather protocol v2 run {pointer['run_id']}")
    model.save(str(run_dir))
    print(f"Published model run {pointer['run_id']} with relative validation error {score:.4f}.")
    return True


def pull_best_run(project) -> None:
    registry = project.get_model_registry()
    if registry.get_model(PROTOCOL_MODEL_NAME, version=1) is not None:
        best = registry.get_best_model(PROTOCOL_MODEL_NAME, metric="publication_order", direction="max")
    else:
        best = registry.get_best_model(MODEL_NAME, metric="relative_validation_error", direction="min")
    if best is None:
        raise RuntimeError("No model is registered. Bootstrap the cloud project first.")
    downloaded = Path(best.download())
    manifest = json.loads((downloaded / "manifest.json").read_text(encoding="utf-8"))
    run_dir = REGISTRY / "runs" / manifest["run_id"]
    if not run_dir.exists():
        run_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(downloaded, run_dir)
    (REGISTRY / "current.json").write_text(json.dumps({"run_id": manifest["run_id"]}), encoding="utf-8")


def refresh_history() -> None:
    path = DATA_DIR / "training_features.csv"
    old = pd.read_csv(path, parse_dates=["timestamp"])
    start, end = date.today() - timedelta(days=100), date.today() - timedelta(days=5)
    for source in [*WEATHER_VARIABLES, *AIR_VARIABLES]:
        flag = f"{source}_was_missing"
        if flag in old:
            old[source] = old[source].mask(old[flag].astype(str).str.lower().isin(["true", "1", "1.0"]))
    old_weather = old.loc[old["timestamp"] < pd.Timestamp(start), ["timestamp", *WEATHER_VARIABLES]]
    weather = fetch_weather_history(start, end)
    weather["timestamp"] = pd.to_datetime(weather["timestamp"])
    weather = pd.concat([old_weather, weather], ignore_index=True).drop_duplicates("timestamp", keep="last")
    old_air = old[["timestamp", *AIR_VARIABLES]]
    air = fetch_recent_air_history()
    air["timestamp"] = pd.to_datetime(air["timestamp"])
    air = pd.concat([old_air, air], ignore_index=True).drop_duplicates("timestamp", keep="last")
    frame = build_training_frame(weather, air)
    from src.power_features import enabled, augment
    if enabled():
        frame = augment(frame, existing=old)
    frame.to_csv(path, index=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["bootstrap", "restore", "restore-forecast", "sync", "train", "train-if-requested"])
    args = parser.parse_args()
    project = connect()
    if args.action == "bootstrap":
        history = DATA_DIR / "training_features.csv"
        from src.bootstrap_data import seed_history

        if not seed_history(DATA_DIR):
            from src.historical_backfill import backfill

            backfill(date(2022, 8, 1), date.today() - timedelta(days=5), history)
        if not (REGISTRY / "current.json").exists():
            train_hourly(history, REGISTRY)
        push_features(project, HISTORY, DATA_DIR / "training_features.csv", True)
        publish_run(project)
        pull_best_run(project)
        from workflow import run_workflow

        run_workflow()
        push_features(project, LIVE, DATA_DIR / "live_features.csv", False)
        push_records(project)
    elif args.action == "restore":
        pull_history(project)
        pull_best_run(project)
        pull_records(project)
    elif args.action == "restore-forecast":
        # Forecast runs need the model and training history. The full records
        # group can be large and is not needed to issue a forecast; forecast
        # and observation ledgers are carried forward in the workflow cache.
        pull_history(project)
        pull_best_run(project)
    elif args.action == "sync":
        if (DATA_DIR / "live_features.csv").exists():
            push_features(project, LIVE, DATA_DIR / "live_features.csv", False)
        push_records(project)
    else:
        drift_request = None
        if args.action == "train-if-requested":
            request = DATA_DIR / "retraining_requested.json"
            if request.exists():
                drift_request = json.loads(request.read_text(encoding="utf-8"))
            if not drift_request or drift_request.get("status") != "pending":
                print("No pending retraining request.")
                return
        refresh_history()
        run_dir = train_hourly(DATA_DIR / "training_features.csv", REGISTRY)
        push_features(project, HISTORY, DATA_DIR / "training_features.csv", True)
        promoted = publish_run(project)
        from src.monitoring import write_json

        result = {"status": "completed", "time": datetime.now(timezone.utc).isoformat(),
                  "run_id": run_dir.name, "promoted": promoted,
                  "trigger": "drift" if drift_request else "scheduled_or_manual"}
        if drift_request:
            result["request_time"] = drift_request.get("time")
            result["previous_run_id"] = drift_request.get("run_id")
            result["trigger_metrics"] = [
                event.get("metric") for event in drift_request.get("events", [])
                if event.get("action") == "retrain_requested"
            ]
        write_json("retraining_requested.json", result)
        pull_best_run(project)
        push_records(project)


if __name__ == "__main__":
    main()
