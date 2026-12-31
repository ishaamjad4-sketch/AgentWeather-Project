"""Verify the keyless report against a fresh forecast."""

from agents.hazard_alerts import build_alerts
from agents.weather_report import write_report
from src.hourly_models import generate_forecast


def main():
    forecast = generate_forecast(persist=False)
    report = write_report(forecast, build_alerts(forecast), use_llm=False)
    if len(forecast) != 24 or "weather outlook" not in report:
        raise RuntimeError("Local report verification failed.")
    print(f"Local weather report verified for {len(forecast)} forecast hours.")


if __name__ == "__main__":
    main()
