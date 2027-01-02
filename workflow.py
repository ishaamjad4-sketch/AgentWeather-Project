"""Run the forecast, alert, report and drift agents with LangGraph."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import TypedDict

import pandas as pd
from langgraph.graph import END, START, StateGraph

from agents.hazard_alerts import build_alerts
from agents.weather_report import write_report
from src.config import DATA_DIR
from src.hourly_models import REGISTRY, fetch_recent_frame, generate_forecast, train_hourly
from src.monitoring import append_log, check_drift, save_observations, write_json
from src.notify_team import notify_drift


class WeatherState(TypedDict, total=False):
    previous_state: dict
    issued_at: str
    run_id: str
    forecast: list[dict]
    alerts: list[dict]
    report: str
    report_date: str
    report_mode: str
    drift: dict


def forecast_node(state: WeatherState) -> dict:
    recent = fetch_recent_frame()
    forecast = generate_forecast(recent_frame=recent)
    save_observations(recent)
    recent.to_csv(DATA_DIR / "live_features.csv", index=False)
    pointer = json.loads((REGISTRY / "current.json").read_text(encoding="utf-8"))
    from src.provider_benchmark import capture
    import requests
    try:
        capture(pd.Timestamp(recent.iloc[-1]["timestamp"]).isoformat(), pointer["run_id"], forecast)
    except (requests.RequestException, ValueError, KeyError) as error:
        append_log("failure_log.jsonl", {"time": datetime.now(timezone.utc).isoformat(),
                                         "agent": "provider_benchmark", "error": type(error).__name__})
    records = json.loads(forecast.to_json(orient="records", date_format="iso"))
    return {"issued_at": pd.Timestamp(recent.iloc[-1]["timestamp"]).isoformat(),
            "run_id": pointer["run_id"], "forecast": records}


def alert_node(state: WeatherState) -> dict:
    return {"alerts": build_alerts(pd.DataFrame(state["forecast"]))}


def report_node(state: WeatherState) -> dict:
    previous = state.get("previous_state", {})
    today = state["issued_at"][:10]
    previous_codes = {alert["code"] for alert in previous.get("alerts", [])}
    new_alert = any(alert["code"] not in previous_codes for alert in state["alerts"])
    mode = "language" if os.getenv("AGENTWEATHER_LLM_ENABLED", "1") == "1" else "local"
    if (previous.get("report_date") == today and previous.get("report") and not new_alert
            and previous.get("report_mode", "local") == mode):
        return {"report": previous["report"], "report_date": today, "report_mode": mode}
    report = write_report(pd.DataFrame(state["forecast"]), state["alerts"])
    return {"report": report, "report_date": today, "report_mode": mode}


def drift_node(state: WeatherState) -> dict:
    drift = check_drift(state["run_id"])
    if drift["retrain_requested"]:
        drift["notification"] = notify_drift(drift["events"])
    if drift["retrain_requested"] and os.getenv("AGENTWEATHER_AUTO_RETRAIN") == "1":
        try:
            run_dir = train_hourly(DATA_DIR / "training_features.csv", REGISTRY)
            write_json("retraining_requested.json", {"status": "completed", "time": datetime.now(timezone.utc).isoformat(),
                                                     "run_id": run_dir.name})
            drift["retraining_status"] = "completed"
        except Exception as error:
            append_log("failure_log.jsonl", {"time": datetime.now(timezone.utc).isoformat(),
                                             "agent": "drift", "error": str(error)})
            drift["retraining_status"] = "failed"
    return {"drift": drift}


builder = StateGraph(WeatherState)
builder.add_node("forecast", forecast_node)
builder.add_node("alert", alert_node)
builder.add_node("report", report_node)
builder.add_node("drift", drift_node)
builder.add_edge(START, "forecast")
builder.add_edge("forecast", "alert")
builder.add_edge("alert", "drift")
builder.add_edge("drift", "report")
builder.add_edge("report", END)
weather_workflow = builder.compile()


def run_workflow() -> dict:
    state_path = DATA_DIR / "agent_state.json"
    previous = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    try:
        state = weather_workflow.invoke({"previous_state": previous})
        state.pop("previous_state", None)
        from src.alert_evaluation import evaluate
        state["alert_evaluation"] = evaluate(DATA_DIR / "forecast_ledger.csv", DATA_DIR / "observations.csv")
        state["completed_at"] = datetime.now(timezone.utc).isoformat()
        state["workflow_run_id"] = os.getenv("GITHUB_RUN_ID")
        write_json("agent_state.json", state)
        return state
    except Exception as error:
        append_log("failure_log.jsonl", {"time": datetime.now(timezone.utc).isoformat(),
                                         "agent": "workflow", "error": str(error)})
        raise


if __name__ == "__main__":
    result = run_workflow()
    print(result["report"])
    for alert in result["alerts"]:
        print(f"{alert['code']}: {alert['message']}")
    print(f"Drift retraining requested: {result['drift']['retrain_requested']}")
