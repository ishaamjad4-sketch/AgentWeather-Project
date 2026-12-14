import json
from pathlib import Path


# Project paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = BASE_DIR / "data" / "processed_weather.json"


class AQIAgent:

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

    def get_aqi_category(self, aqi):

        if aqi is None:
            return "Unavailable"

        if aqi <= 50:
            return "Good"
        elif aqi <= 100:
            return "Moderate"
        elif aqi <= 150:
            return "Unhealthy for Sensitive Groups"
        elif aqi <= 200:
            return "Unhealthy"
        elif aqi <= 300:
            return "Very Unhealthy"
        else:
            return "Hazardous"

    def get_aqi_report(self):

        aqi = self.data.get("aqi", {})

        if not aqi:
            return "AQI data is unavailable."

        value = aqi.get("value")
        category = self.get_aqi_category(value)

        report = f"""
        ===== AQI AGENT REPORT =====

        US AQI: {value}
        Air Quality Category: {category}

        PM2.5: {aqi.get('pm2_5')}
        PM10: {aqi.get('pm10')}
        Carbon Monoxide: {aqi.get('carbon_monoxide')}
        Nitrogen Dioxide: {aqi.get('nitrogen_dioxide')}
        Sulphur Dioxide: {aqi.get('sulphur_dioxide')}
        Ozone: {aqi.get('ozone')}

        Location Coordinates:
        Latitude: {aqi.get('location', {}).get('latitude')}
        Longitude: {aqi.get('location', {}).get('longitude')}

        Time: {aqi.get('time')}

        =============================
        """

        return report


# Run AQI Agent
if __name__ == "__main__":

    agent = AQIAgent()

    print(agent.get_aqi_report())