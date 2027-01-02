"""AgentWeather forecast and evaluation dashboard."""
import json
import logging
import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from agents.grounding import check_report
from src.config import CITY, DATA_DIR
from dashboard.analytics import comparison_view, eda_view, prospective_view, explanation_view
from dashboard.analytics import METRIC_LABELS

st.set_page_config(
    page_title="AgentWeather | Weather intelligence",
    page_icon=str(BASE_DIR / "dashboard" / "mark.png"),
    layout="wide",
)

try:
    st.secrets.get("HOPSWORKS_API_KEY")
except FileNotFoundError:
    pass

cloud = bool(os.getenv("HOPSWORKS_API_KEY") and os.getenv("HOPSWORKS_PROJECT"))


@st.cache_data(ttl=300)
def refresh_cloud_records():
    from src.cloud_runner import connect, pull_records
    pull_records(connect())


@st.cache_data(ttl=900)
def refresh_cloud_analytics():
    from src.cloud_runner import connect, pull_best_run, pull_history
    project = connect()
    pull_history(project)
    pull_best_run(project)


@st.cache_data(ttl=900, max_entries=1)
def live_project_forecast():
    from dashboard.live_forecast import forecast_from_bundle
    registry = DATA_DIR / "hourly_models"
    if not (registry / "current.json").is_file():
        registry = BASE_DIR / "dashboard" / "model_registry"
    return forecast_from_bundle(registry)


def workflow_history():
    path = DATA_DIR / "agent_state.json"
    if not path.exists():
        path = DATA_DIR / "dashboard_evidence" / "agent_snapshot.json"
    if not path.exists():
        st.info("No workflow history is available.")
        return
    state = json.loads(path.read_text(encoding="utf-8"))
    st.subheader("Previous workflow")
    st.caption(f"Workflow completed · {state.get('completed_at', 'Not recorded')}")
    st.caption(f"Forecast origin · {state.get('issued_at', 'Unknown')}")
    if state.get("workflow_run_id"):
        st.caption(f"GitHub Actions run {state['workflow_run_id']}")
    if "dashboard_evidence" in path.parts:
        st.caption("Archived workflow snapshot")
    st.markdown(state.get("report", "Report unavailable."))
    st.subheader("Agent alerts")
    alerts = state.get("alerts", [])
    if not alerts:
        st.caption("No alerts recorded for this workflow.")
    for alert in alerts:
        with st.expander(f"{alert.get('code', 'alert').replace('_', ' ').title()} · {alert.get('valid_time', 'Unknown time')}"):
            st.write(alert.get("message", ""))
            if alert.get("workflow_commentary"):
                st.caption("Generated summary of all alerts")
                st.write(alert["workflow_commentary"])
            for audience, advice in alert.get("audiences", {}).items():
                st.write(f"**{audience.title()}** · {advice}")
    st.subheader("Alert quality")
    quality = pd.DataFrame(state.get("alert_evaluation", []))
    if quality.empty:
        st.caption("No matched forecast and provider observations available for assessment.")
    else:
        st.caption("Hourly rule agreement with provider values. Independent hazard outcomes are needed to assess real-world alert quality.")
        st.dataframe(quality, hide_index=True, width="stretch")
    st.subheader("Drift monitoring")
    events = pd.DataFrame(state.get("drift", {}).get("events", []))
    if events.empty:
        st.caption("No drift events recorded in this run.")
    else:
        requested = int(events["action"].eq("retrain_requested").sum()) if "action" in events else 0
        scored = int(events["score"].notna().sum()) if "score" in events else 0
        a, b, c = st.columns(3)
        a.metric("Scored checks", scored)
        b.metric("Retraining flags", requested)
        c.metric("Model checks", int(events["type"].eq("model").sum()) if "type" in events else 0)
        st.caption("An empty score means there was insufficient data for that check.")
        st.dataframe(events, hide_index=True, width="stretch", alt="Drift events from the previous workflow")
    st.subheader("Agent calls")
    totals = state.get("call_totals")
    for label, filename, key in [("Failed calls", "failure_log.jsonl", "recent_failures"),
                                 ("Agent call activity", "agent_calls.jsonl", "recent_calls")]:
        log_path = DATA_DIR / filename
        if log_path.exists() and log_path.stat().st_size:
            log = pd.read_json(log_path, lines=True).tail(100)
        elif key in state:
            log = pd.DataFrame(state[key])
        else:
            st.caption(f"{label}: no log is available in this snapshot.")
            continue
        with st.expander(f"{label} ({len(log)} recent)"):
            if log.empty:
                st.caption("None recorded.")
            else:
                visible = [c for c in ["time", "agent", "provider", "model", "status", "latency_ms", "error"] if c in log]
                st.dataframe(log[visible], hide_index=True, width="stretch", alt=f"Recent {label.lower()}")
    if totals:
        st.caption(f"Totals at publication: {totals['calls']} calls, {totals['failures']} failures.")


def recent_agent_report():
    """Return the agent report and its completion time if it is recent enough."""
    for path in (DATA_DIR / "agent_state.json", DATA_DIR / "dashboard_evidence" / "agent_snapshot.json"):
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
            completed = pd.to_datetime(state["completed_at"], utc=True)
            if pd.Timestamp.now(tz="UTC") - completed <= pd.Timedelta(hours=26):
                # The daily report may predate this hour's numbers, so only
                # reject one that denies or omits the alerts recorded with it.
                reason = check_report(state["report"], {"alerts": state.get("alerts", [])})
                if reason and not reason.startswith("unsupported number"):
                    continue
                return state["report"], completed.tz_convert("Asia/Karachi")
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return None, None


def forecast_overview(forecast, live):
    if forecast is None or forecast.empty:
        st.info("No forecast is available at this time.")
        return
    first = forecast.iloc[0]
    st.subheader("Forecast at a glance")
    st.caption(f"First forecast hour · {pd.Timestamp(first['valid_time']):%d %b %Y, %H:%M} local time")
    cards = [
        ("temperature_c", "Temperature", "°C", 1),
        ("aqi", "US air quality index", "", 1),
        ("uv_index", "UV index", "", 1),
        ("rain_probability", "Rain probability", "%", 100),
        ("humidity_pct", "Humidity", "%", 1),
        ("precipitation_mm", "Precipitation", " mm", 1),
        ("wind_speed_ms", "Wind speed", " m/s", 1),
        ("wind_direction_deg", "Wind direction (from)", "°", 1),
    ]
    with st.grid(4, min_column_width=155, gap="small"):
        for column, label, unit, scale in cards:
            values = pd.to_numeric(forecast.get(column, pd.Series(dtype=float)), errors="coerce") * scale
            value = values.iloc[0] if not values.empty else float("nan")
            display = f"{value:.1f}{unit}" if pd.notna(value) else "Unavailable"
            trend = [] if column == "wind_direction_deg" else values.dropna().tolist()
            st.metric(label, display, border=True, chart_data=trend if len(trend) > 1 else None)

    chart_col, report_col = st.columns([2, 1], gap="medium")
    with chart_col:
        with st.container(border=True):
            st.subheader("Hourly outlook")
            metric = st.selectbox(
                "Forecast variable",
                [c for c in METRIC_LABELS if c in forecast],
                format_func=METRIC_LABELS.get,
                key="forecast_variable",
            )
            st.line_chart(
                forecast, x="valid_time", y=metric, height=300,
                x_label="Local time", y_label=METRIC_LABELS[metric],
                alt=f"Hourly {METRIC_LABELS[metric]} across the forecast period",
            )
            with st.expander("Hourly data"):
                st.dataframe(forecast, hide_index=True, width="stretch", alt="Hourly forecast values")
                st.download_button("Download forecast CSV", forecast.to_csv(index=False), "hourly_forecast.csv", "text/csv")
    from agents.hazard_alerts import build_alerts
    # Page views must not call a language model.
    alerts = build_alerts(forecast, generate_commentary=False)
    with report_col:
        with st.container(border=True):
            st.subheader("Forecast assessment")
            if alerts:
                for alert in alerts:
                    st.markdown(f"**{alert['code'].replace('_', ' ').title()}**")
                    st.write(alert["message"])
                    with st.expander("Guidance"):
                        for audience, advice in alert["audiences"].items():
                            st.write(f"**{audience.title()}** · {advice}")
            else:
                st.write("No project alert thresholds reached.")
            st.caption("Project thresholds provide general guidance. Check official local advisories when needed.")
    if live:
        from agents.weather_report import _fallback, _summary
        with st.container(border=True):
            st.subheader("Weather briefing")
            report, completed = recent_agent_report()
            if report:
                st.caption(f"Written by the Weather Report agent · {completed:%d %b %Y, %H:%M} PKT")
                st.markdown(report)
            else:
                st.caption("Built from the live forecast. No agent report from the last 26 hours is available.")
                st.markdown(_fallback(_summary(forecast, alerts)))


st.caption("AGENTWEATHER  /  FORECAST OPERATIONS")
st.title("Weather intelligence")
st.caption(f"{CITY}, Pakistan  ·  Hourly weather and air quality outlook")

if cloud:
    try:
        refresh_cloud_records()
        refresh_cloud_analytics()
    except Exception as error:
        st.warning(f"Cloud records could not be refreshed ({type(error).__name__}).")

try:
    forecast = live_project_forecast()
    live = True
except Exception:
    logging.getLogger(__name__).exception("Live forecast failed")
    live = False
    path = DATA_DIR / "hourly_forecast.csv"
    if not path.exists():
        path = DATA_DIR / "dashboard_evidence" / "forecast_snapshot.csv"
    forecast = pd.read_csv(path, parse_dates=["valid_time"]) if path.exists() else None

with st.container(horizontal=True, vertical_alignment="center"):
    st.badge("Live model output" if live else "Saved forecast", color="green" if live else "orange")
    st.caption("24-hour horizon  ·  Asia/Karachi  ·  Cache: 15 minutes")

if not live:
    st.warning("Live data is currently unavailable. Any displayed forecast is a saved example.")

overview, comparison, exploration, prospective, explanations, history = st.tabs([
    "Forecast overview", "Model evaluation", "Data exploration", "Prospective AQI", "Explanations", "Agent activity"
])
with overview:
    forecast_overview(forecast, live)
with comparison:
    st.subheader("Model evaluation")
    comparison_view(DATA_DIR)
with exploration:
    st.subheader("Historical data exploration")
    eda_view(DATA_DIR)
with prospective:
    st.subheader("Prospective AQI evaluation")
    prospective_view(DATA_DIR)
with explanations:
    st.subheader("Model explanations")
    explanation_view(DATA_DIR)
with history:
    workflow_history()

if not cloud:
    with st.sidebar:
        st.subheader("Workflow tools")
        st.caption("Local workflow actions")
        if st.button("Run forecast and agents"):
            try:
                from workflow import run_workflow
                run_workflow()
                st.rerun()
            except Exception as error:
                st.error(f"Workflow failed ({type(error).__name__}).")
        if st.button("Update API snapshot"):
            try:
                import main as collector
                if collector.main():
                    st.success("API snapshot updated.")
                else:
                    st.warning("One or more sources failed.")
            except Exception as error:
                st.error(f"Collection failed ({type(error).__name__}).")
