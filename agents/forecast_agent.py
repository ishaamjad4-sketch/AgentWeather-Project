import json
from pathlib import Path


# Project paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = BASE_DIR / "data" / "processed_weather.json"


class ForecastAgent:

    def __init__(self):
        self.data = self.load_data()

    def load_data(self):

        try:
            with open(DATA_FILE, "r", encoding="utf-8") as file:
                return json.load(file)

        except FileNotFoundError:
            print("Processed weather data file not found!")
            return {}

        except json.JSONDecodeError:
            print("Invalid JSON data!")
            return {}

    def get_rain_status(self, probability):

        if probability is None:
            return "Unknown"
        elif probability < 0.3:
            return "Low chance of rain"
        elif probability < 0.6:
            return "Moderate chance of rain"
        else:
            return "High chance of rain"

    def get_forecast_report(self):

        forecast = self.data.get("weather_forecast", [])

        if not forecast:
            return "Weather forecast is unavailable."

        report = "\n===== FORECAST AGENT REPORT =====\n"

        for item in forecast[:8]:

            rain_probability = item.get("rain_probability")

            report += f"""
Date & Time: {item.get('datetime')}
Temperature: {item.get('temperature')} °C
Feels Like: {item.get('feels_like')} °C
Humidity: {item.get('humidity')} %
Weather: {item.get('description')}
Wind Speed: {item.get('wind_speed')} m/s
Rain Probability: {rain_probability}
Rain Status: {self.get_rain_status(rain_probability)}
----------------------------------
"""

        return report


# Run Forecast Agent
if __name__ == "__main__":

    agent = ForecastAgent()

    print(agent.get_forecast_report())