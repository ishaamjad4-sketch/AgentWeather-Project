from typing import TypedDict

from langgraph.graph import StateGraph, START, END

from agents.weather_agent import WeatherAgent
from agents.aqi_agent import AQIAgent
from agents.uv_agent import UVAgent
from agents.forecast_agent import ForecastAgent


# =====================================
# 1. DEFINE WORKFLOW STATE
# =====================================

class WeatherState(TypedDict, total=False):
    weather_report: str
    aqi_report: str
    uv_report: str
    forecast_report: str


# =====================================
# 2. DEFINE AGENT NODES
# =====================================

def weather_node(state: WeatherState):

    agent = WeatherAgent()

    return {
        "weather_report": agent.get_weather_report()
    }


def aqi_node(state: WeatherState):

    agent = AQIAgent()

    return {
        "aqi_report": agent.get_aqi_report()
    }


def uv_node(state: WeatherState):

    agent = UVAgent()

    return {
        "uv_report": agent.get_uv_report()
    }


def forecast_node(state: WeatherState):

    agent = ForecastAgent()

    return {
        "forecast_report": agent.get_forecast_report()
    }


# =====================================
# 3. BUILD LANGGRAPH WORKFLOW
# =====================================

builder = StateGraph(WeatherState)

builder.add_node("weather", weather_node)
builder.add_node("aqi", aqi_node)
builder.add_node("uv", uv_node)
builder.add_node("forecast", forecast_node)


# Connect nodes in sequence

builder.add_edge(START, "weather")
builder.add_edge("weather", "aqi")
builder.add_edge("aqi", "uv")
builder.add_edge("uv", "forecast")
builder.add_edge("forecast", END)


# Compile workflow

weather_workflow = builder.compile()


# =====================================
# 4. RUN WORKFLOW
# =====================================

if __name__ == "__main__":

    print("\n================================")
    print("   LANGGRAPH WEATHER WORKFLOW")
    print("================================")

    result = weather_workflow.invoke({})

    print("\nCURRENT WEATHER:")
    print(result["weather_report"])

    print("\nAIR QUALITY:")
    print(result["aqi_report"])

    print("\nUV INFORMATION:")
    print(result["uv_report"])

    print("\nWEATHER FORECAST:")
    print(result["forecast_report"])

    print("\n================================")
    print(" LANGGRAPH WORKFLOW COMPLETED")
    print("================================")