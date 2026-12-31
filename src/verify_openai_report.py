"""Generate a fresh report to verify the OpenAI integration."""

from agents.hazard_alerts import build_alerts
from agents.weather_report import write_report
from src.hourly_models import generate_forecast


def main():
    forecast = generate_forecast(persist=False)
    alerts = build_alerts(forecast)
    report = write_report(forecast, alerts, require_llm=True)
    print(f"OpenAI report generation succeeded ({len(report)} characters).")


if __name__ == "__main__":
    main()
