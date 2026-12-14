import json
from pathlib import Path


# Project paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = BASE_DIR / "data" / "processed_weather.json"


class UVAgent:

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

    def get_uv_category(self, uv):

        if uv is None:
            return "Unavailable"

        if uv < 3:
            return "Low"
        elif uv < 6:
            return "Moderate"
        elif uv < 8:
            return "High"
        elif uv < 11:
            return "Very High"
        else:
            return "Extreme"

    def get_uv_report(self):

        uv_forecast = self.data.get("uv_forecast", [])

        if not uv_forecast:
            return "UV forecast data is unavailable."

        report = "\n===== UV AGENT REPORT =====\n"

        for item in uv_forecast[:12]:

            uv = item.get("uv_index")
            category = self.get_uv_category(uv)

            report += f"""
Time: {item.get('time')}
UV Index: {uv}
Category: {category}
----------------------------
"""

        return report


# Run UV Agent
if __name__ == "__main__":

    agent = UVAgent()

    print(agent.get_uv_report())