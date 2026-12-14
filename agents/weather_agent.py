import json
from pathlib import Path


# Project paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = BASE_DIR / "data" / "processed_weather.json"


class WeatherAgent:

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

    def get_weather_report(self):

        weather = self.data.get("weather_current", {})

        if not weather:
            return "Weather data is unavailable."

        report = f"""
        ===== WEATHER AGENT REPORT =====

        City: {weather.get('city')}
        Temperature: {weather.get('temperature')} °C
        Feels Like: {weather.get('feels_like')} °C
        Humidity: {weather.get('humidity')} %
        Pressure: {weather.get('pressure')} hPa
        Weather: {weather.get('description')}
        Wind Speed: {weather.get('wind_speed')} m/s

        =================================
        """

        return report


# Run Weather Agent
if __name__ == "__main__":

    agent = WeatherAgent()

    print(agent.get_weather_report())