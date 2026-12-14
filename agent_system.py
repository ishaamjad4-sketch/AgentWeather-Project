from agents.weather_agent import WeatherAgent
from agents.aqi_agent import AQIAgent
from agents.uv_agent import UVAgent
from agents.forecast_agent import ForecastAgent


class AgentSystem:

    def __init__(self):
        self.weather_agent = WeatherAgent()
        self.aqi_agent = AQIAgent()
        self.uv_agent = UVAgent()
        self.forecast_agent = ForecastAgent()

    def run_all_agents(self):

        print("\n====================================")
        print("       AGENT WEATHER SYSTEM")
        print("====================================")

        print(self.weather_agent.get_weather_report())

        print(self.aqi_agent.get_aqi_report())

        print(self.uv_agent.get_uv_report())

        print(self.forecast_agent.get_forecast_report())

        print("\n====================================")
        print("       ALL AGENTS COMPLETED")
        print("====================================")


if __name__ == "__main__":

    system = AgentSystem()

    system.run_all_agents()