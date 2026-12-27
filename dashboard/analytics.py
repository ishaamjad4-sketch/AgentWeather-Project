"""Dashboard views for saved evaluation, EDA and prospective results."""

import json
from pathlib import Path

import pandas as pd
import streamlit as st

METRIC_LABELS = {
    'temperature_c': 'Temperature (°C)', 'humidity_pct': 'Humidity (%)',
    'precipitation_mm': 'Precipitation (mm)', 'rain_probability': 'Rain probability',
    'aqi': 'US AQI', 'uv_index': 'UV index', 'wind_speed_ms': 'Wind speed (m/s)',
    'wind_direction_deg': 'Wind direction (°)',
}
WORKFLOW_URL = 'https://github.com/ishaamjad4-sketch/AgentWeather-Project/actions/workflows/aqi-prospective.yml'


def read_csv(path):
    if not path.is_file() or not path.stat().st_size:
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except (pd.errors.EmptyDataError, pd.errors.ParserError):
        return pd.DataFrame()


def comparison_view(data_dir):
    scores = read_csv(data_dir / 'rolling_evaluation_backfilled' / 'scores.csv')
    if scores.empty:
        st.info('Seasonal evaluation scores are not available yet.')
        return
    improved = read_csv(data_dir / 'aqi_lstm_improved' / 'scores.csv')
    if not improved.empty:
        improved = improved[improved['model'].eq('residual_lstm')].copy()
        improved['metric'] = 'aqi'
        scores = pd.concat([scores, improved], ignore_index=True)
    metrics = [m for m in METRIC_LABELS if m in scores['metric'].unique()]
    metric = st.selectbox('Evaluation metric', metrics, format_func=METRIC_LABELS.get, key='evaluation_metric')
    selected = scores[scores['metric'].eq(metric)].copy()
    score = 'brier' if metric == 'rain_probability' else 'rmse'
    folds = ['validation_1', 'validation_2', 'validation_3', 'final_holdout']
    selected['fold'] = pd.Categorical(selected['fold'], categories=folds, ordered=True)
    st.caption(f'{score.upper()} by evaluation block. Lower is better. The final block was previously examined.')
    chart = selected.pivot(index='fold', columns='model', values=score).reindex(folds)
    st.line_chart(chart, alt="Model error across evaluation blocks")
    validation = selected[selected['fold'].isin(folds[:3])].groupby('model', observed=True)[score].mean().sort_values()
    st.write('Mean validation score')
    st.dataframe(validation.rename(score).reset_index(), hide_index=True, width='stretch')
    st.dataframe(selected.sort_values(['fold', score]), hide_index=True, width='stretch')
    st.caption('The residual AQI LSTM uses additional weather inputs. Its scores are not a controlled architecture-only comparison.')
    diagnostics = read_csv(data_dir / 'rolling_evaluation_backfilled' / 'model_diagnostics.csv')
    if not diagnostics.empty and 'converged' in diagnostics:
        fits = diagnostics[diagnostics['component'].astype(str).str.startswith('sarimax')]
        count = int(fits['converged'].astype(str).str.lower().eq('true').sum())
        st.caption(f'SARIMAX convergence in the backfilled run: {count}/{len(fits)} component fits.')


def eda_view(data_dir):
    directory = data_dir / 'eda_backfilled'
    summary = read_csv(directory / 'summary.csv')
    if summary.empty:
        st.info('Backfilled EDA summaries are not available yet.')
        return
    st.caption('Coverage uses available provider-modelled values. Wind direction requires circular interpretation.')
    st.dataframe(summary, hide_index=True, width='stretch')
    metrics = [m for m in METRIC_LABELS if m in summary['metric'].values]
    metric = st.selectbox('Explore a metric', metrics, format_func=METRIC_LABELS.get, key='eda_metric')
    image = directory / f'{metric}.png'
    if image.is_file():
        st.image(str(image), width='stretch')
    hourly = read_csv(directory / f'{metric}_hourly.csv')
    monthly = read_csv(directory / f'{metric}_monthly.csv')
    if not hourly.empty:
        st.write('Hourly pattern')
        st.line_chart(hourly.set_index(hourly.columns[0])["mean"], alt="Mean values by hour of day")
    if not monthly.empty:
        st.write('Monthly pattern')
        st.line_chart(monthly.set_index(monthly.columns[0])["mean"], alt="Mean values by month")


def prospective_view(data_dir):
    published = Path(__file__).resolve().parent / "aqi_evidence"
    local = data_dir / "aqi_prospective"
    directory = published if (published / "status.json").is_file() else local
    status_path = directory / "status.json"
    if status_path.is_file():
        try:
            summary = json.loads(status_path.read_text(encoding="utf-8"))
            a, b, c = st.columns(3)
            a.metric("Forecast hours", summary.get("forecast_rows", 0), border=True)
            b.metric("Matched hours", summary.get("matched_rows", 0), border=True)
            c.metric("Scored origin days", summary.get("scored_origin_days", 0), border=True)
            if summary.get("published_at"):
                stamp = pd.to_datetime(summary["published_at"], utc=True).tz_convert("Asia/Karachi")
                st.caption(f"Source: {summary.get('source', 'Published summary')} · Published {stamp:%d %b %Y, %H:%M} PKT")
            else:
                st.caption("Local ledger snapshot")
            scores = read_csv(directory / "scores.csv")
            if not scores.empty and {"lead", "model", "rmse"}.issubset(scores.columns):
                if "model_id" in scores and scores["model_id"].nunique() > 1:
                    ids = scores["model_id"].dropna().unique().tolist()
                    selected_id = st.selectbox("Candidate model version", ids, key="prospective_model")
                    scores = scores[scores["model_id"].eq(selected_id)]
                overall = scores[scores["lead"].astype(str).eq("all")]
                if not overall.empty:
                    st.subheader("Overall performance")
                    st.dataframe(overall, hide_index=True, width="stretch", alt="AQI candidate and baseline scores")
                leads = scores[~scores["lead"].astype(str).eq("all")].copy()
                if not leads.empty:
                    leads["lead"] = pd.to_numeric(leads["lead"])
                    chart = leads.pivot_table(index="lead", columns="model", values="rmse")
                    st.line_chart(chart, x_label="Lead hours", y_label="RMSE", alt="Prospective AQI error by forecast lead")
            else:
                st.info("Scores will appear as forecast hours mature.")
            st.caption("Hourly forecasts overlap. Reference AQI values are provider-modelled estimates.")
        except (ValueError, KeyError, TypeError):
            st.warning("The published evaluation summary could not be read.")
    else:
        st.info("No evaluation summary has been published yet.")
    st.markdown(f"[View GitHub Actions runs and downloadable snapshots]({WORKFLOW_URL})")



def explanation_view(data_dir):
    path = data_dir / 'dashboard_evidence' / 'feature_importance.csv'
    source = 'Saved hourly model snapshot'
    pointer = data_dir / 'hourly_models' / 'current.json'
    if pointer.is_file():
        try:
            run_id = json.loads(pointer.read_text(encoding='utf-8'))['run_id']
            active = pointer.parent / 'runs' / run_id / 'feature_importance.csv'
            if active.is_file():
                path = active
                source = 'Active hourly model'
        except (ValueError, KeyError):
            pass
    importance = read_csv(path)
    if importance.empty:
        st.info('Feature-importance evidence is not available yet.')
        return
    metrics = list(importance['metric'].unique())
    metric = st.selectbox('Explanation metric', metrics, format_func=lambda m: METRIC_LABELS.get(m, m), key='saved_explanation')
    selected = importance[importance['metric'].eq(metric)].nlargest(12, 'importance')
    if not selected.empty:
        st.caption(f"{source} · {selected.iloc[0]['method']}. Importance describes association.")
        st.bar_chart(selected.set_index("feature")["importance"], alt="Relative importance of the selected model features")


def render_analytics(data_dir: Path):
    st.header('Model and data analytics')
    comparison, eda, prospective, explanations = st.tabs(['Model comparison', 'Data exploration', 'Prospective AQI', 'Explanations'])
    with comparison:
        comparison_view(data_dir)
    with eda:
        eda_view(data_dir)
    with prospective:
        prospective_view(data_dir)
    with explanations:
        explanation_view(data_dir)
