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
from dashboard.analytics import render_analytics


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

@st.cache_data(ttl=900, max_entries=1)
def live_project_forecast():
    from src.hourly_models import generate_forecast

    return generate_forecast(registry=BASE_DIR / "dashboard" / "model_registry", persist=False)


st.header("Next 24 hours")
try:
    forecast = live_project_forecast()
    live = True
    st.success("Live project-model forecast · refreshed at most every 15 minutes")
except Exception as error:
    live = False
    import logging
    logging.getLogger(__name__).exception("Live forecast failed")
    st.caption(f"Forecast error: {type(error).__name__}: {error}")
    st.warning(f"Live forecast unavailable ({type(error).__name__}). Showing a saved example if available.")
    forecast_path = DATA_DIR / "hourly_forecast.csv"
    if not forecast_path.exists():
        forecast_path = DATA_DIR / "dashboard_evidence" / "forecast_snapshot.csv"
    forecast = pd.read_csv(forecast_path, parse_dates=["valid_time"]) if forecast_path.exists() else None
    if forecast is not None:
        st.info("Saved forecast example")

if forecast is not None:
    metric = st.selectbox("Forecast metric", [column for column in forecast if column != "valid_time"])
    st.line_chart(forecast.set_index("valid_time")[metric])
    st.dataframe(forecast, width="stretch")
    st.download_button("Download forecast CSV", forecast.to_csv(index=False), "hourly_forecast.csv", "text/csv")
    from agents.hazard_alerts import build_alerts

    alerts = build_alerts(forecast)
    with st.expander("Forecast alerts", expanded=bool(alerts)):
        if not alerts:
            st.write("No project alert thresholds reached.")
        for alert in alerts:
            st.write(f"**{alert['code'].replace('_', ' ').title()}** · {alert['message']}")
            for audience, advice in alert["audiences"].items():
                st.write(f"{audience.title()} · {advice}")

state_path = DATA_DIR / "agent_state.json"
snapshot_state = DATA_DIR / "dashboard_evidence" / "agent_snapshot.json"
if not state_path.exists() and snapshot_state.exists():
    state_path = snapshot_state
st.header("Weather report and alerts")
if live and forecast is not None:
    from agents.weather_report import write_report

    st.caption(f"Forecast starts {forecast.iloc[0]['valid_time']} · local time")
    st.markdown(write_report(forecast, alerts, use_llm=False))
with st.expander("Previous workflow and drift monitoring"):
    if state_path.exists():
        if state_path == snapshot_state:
            st.info("Showing an archived agent report.")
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
        st.dataframe(pd.DataFrame(state.get("drift", {}).get("events", [])), width="stretch")
    else:
        st.info("Agent activity will appear after the workflow runs.")

for label, filename in [("Failed calls", "failure_log.jsonl"), ("LLM call activity", "agent_calls.jsonl")]:
    path = DATA_DIR / filename
    if path.exists() and path.stat().st_size:
        with st.expander(label):
            log = pd.read_json(path, lines=True).tail(100)
            visible = [column for column in ["time", "agent", "model", "status", "latency_ms"] if column in log]
            st.dataframe(log[visible], width="stretch")


render_analytics(DATA_DIR)
