"""Streamlit dashboard for forecasts, agents and model analytics."""

import json
import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st


BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.config import CITY, DATA_DIR


st.set_page_config(page_title="AgentWeather", page_icon="🌤️", layout="wide")

# Accessing Streamlit secrets also makes root level values available to the SDK.
try:
    st.secrets.get("HOPSWORKS_API_KEY")
except FileNotFoundError:
    pass

cloud = bool(os.getenv("HOPSWORKS_API_KEY") and os.getenv("HOPSWORKS_PROJECT"))


@st.cache_data(ttl=300)
def refresh_cloud_records() -> bool:
    from src.cloud_runner import connect, pull_records

    pull_records(connect())
    return True


@st.cache_data(ttl=900)
def refresh_cloud_analytics() -> bool:
    from src.cloud_runner import connect, pull_best_run, pull_history

    project = connect()
    pull_history(project)
    pull_best_run(project)
    return True


st.title("🌤️ AgentWeather")
st.caption(f"Hourly weather and air quality outlook for {CITY}")

if cloud:
    try:
        refresh_cloud_records()
        refresh_cloud_analytics()
    except Exception as error:
        st.warning(f"Cloud data could not be refreshed. Showing any saved data. {type(error).__name__}")
else:
    if st.button("Run forecast and agents"):
        with st.spinner("Generating the next 24 hours of forecasts..."):
            try:
                from workflow import run_workflow

                run_workflow()
                st.rerun()
            except Exception as error:
                st.error(f"Workflow failed. Train the hourly models first if no model run exists. {error}")
    if st.button("Update API snapshot"):
        with st.spinner("Collecting weather data..."):
            try:
                import main as collector

                if collector.main():
                    st.success("API snapshot updated.")
                else:
                    st.error("One or more sources failed. Check the terminal output.")
            except Exception as error:
                st.error(f"Collection failed. {error}")

forecast_path = DATA_DIR / "hourly_forecast.csv"
st.header("Next 24 hours")
if forecast_path.exists():
    forecast = pd.read_csv(forecast_path, parse_dates=["valid_time"])
    metric = st.selectbox("Forecast metric", [column for column in forecast if column != "valid_time"])
    st.line_chart(forecast.set_index("valid_time")[metric])
    st.dataframe(forecast, use_container_width=True)
    st.download_button("Download forecast CSV", forecast.to_csv(index=False), "hourly_forecast.csv", "text/csv")
else:
    st.info("No hourly model forecast is available yet. Train the models and run the workflow.")

state_path = DATA_DIR / "agent_state.json"
st.header("Weather report and alerts")
if state_path.exists():
    state = json.loads(state_path.read_text(encoding="utf-8"))
    st.caption(f"Latest workflow run {state.get('issued_at', 'unknown')}")
    st.markdown(state.get("report", "Report unavailable."))
    for alert in state.get("alerts", []):
        with st.expander(f"{alert['code'].replace('_', ' ').title()} · {alert['valid_time']}"):
            st.write(alert["message"])
            for audience, advice in alert["audiences"].items():
                st.write(f"**{audience.title()}** · {advice}")
    if not state.get("alerts"):
        st.info("No project alert thresholds were reached.")
    st.header("Drift monitoring")
    st.dataframe(pd.DataFrame(state.get("drift", {}).get("events", [])), use_container_width=True)
else:
    st.info("Agent activity will appear after the workflow runs.")

for label, filename in [("Failed calls", "failure_log.jsonl"), ("LLM call activity", "agent_calls.jsonl")]:
    path = DATA_DIR / filename
    if path.exists() and path.stat().st_size:
        with st.expander(label):
            log = pd.read_json(path, lines=True).tail(100)
            visible = [column for column in ["time", "agent", "model", "status", "latency_ms"] if column in log]
            st.dataframe(log[visible], use_container_width=True)

pointer = DATA_DIR / "hourly_models" / "current.json"
if pointer.exists():
    run_id = json.loads(pointer.read_text(encoding="utf-8"))["run_id"]
    run_dir = pointer.parent / "runs" / run_id
    metrics_path = run_dir / "validation_metrics.csv"
    if metrics_path.exists():
        st.header("Model validation")
        metrics = pd.read_csv(metrics_path)
        st.dataframe(metrics[metrics["lead_hours"] == "all"], use_container_width=True)
        metric = st.selectbox("Validation metric", metrics["metric"].unique())
        leads = metrics[(metrics["metric"] == metric) & (metrics["lead_hours"] != "all")].copy()
        if not leads.empty:
            leads["lead_hours"] = pd.to_numeric(leads["lead_hours"])
            score = "brier" if metric == "rain_probability" else "rmse"
            st.line_chart(leads.pivot(index="lead_hours", columns="model", values=score))
    importance_path = run_dir / "feature_importance.csv"
    if importance_path.exists():
        importance = pd.read_csv(importance_path)
        if not importance.empty:
            st.header("Model explanations")
            metric = st.selectbox("Explanation metric", importance["metric"].unique())
            selected = importance[importance["metric"] == metric].nlargest(12, "importance")
            st.caption(f"Method · {selected.iloc[0]['method']}. Importance indicates model association, not causation.")
            st.bar_chart(selected.set_index("feature")["importance"])

history = DATA_DIR / "training_features.csv"
if history.exists():
    st.header("Historical data exploration")
    columns = ["temperature_2m", "relative_humidity_2m", "precipitation", "rain_event", "us_aqi", "uv_index", "wind_speed_10m", "wind_direction_10m"]
    frame = pd.read_csv(history, usecols=["timestamp", *columns], parse_dates=["timestamp"])
    metric = st.selectbox("Historical metric", columns)
    values = pd.to_numeric(frame[metric], errors="coerce").dropna()
    st.caption(f"{len(values):,} available values out of {len(frame):,} hourly rows")
    if not values.empty:
        st.write(values.describe())
        histogram = pd.cut(values, bins=20).value_counts(sort=False)
        histogram.index = histogram.index.astype(str)
        st.bar_chart(histogram)
        st.line_chart(frame.set_index("timestamp")[metric].tail(24 * 7))
