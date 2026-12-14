import json
import streamlit as st
import pandas as pd
from pathlib import Path


# =====================================
# 1. PAGE CONFIGURATION
# =====================================

st.set_page_config(
    page_title="Agent Weather Dashboard",
    page_icon="🌤️",
    layout="wide"
)


# =====================================
# 2. LOAD PROCESSED DATA
# =====================================

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_FILE = BASE_DIR / "data" / "processed_weather.json"


@st.cache_data
def load_data():

    with open(DATA_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


try:
    data = load_data()

except FileNotFoundError:
    st.error("Processed weather data file not found!")
    st.stop()

except Exception as e:
    st.error(f"Error loading data: {e}")
    st.stop()


# =====================================
# 3. DASHBOARD HEADER
# =====================================

weather = data.get("weather_current", {})
aqi = data.get("aqi", {})

city = weather.get("city", "Unknown Location")

st.title("🌤️ Agent Weather Dashboard")

st.subheader(f"Weather Monitoring System - {city}")

st.caption("Powered by OpenWeather and Open-Meteo APIs")
if st.button("🌐 Update Live Data"):
    with st.spinner("Updating weather, AQI and UV data..."):
        try:
            import sys

            if str(BASE_DIR) not in sys.path:
                sys.path.insert(0, str(BASE_DIR))

            import main as data_collector
            from src.data_processor import process_and_save_data

            data_collector.main()
            process_and_save_data()

            load_data.clear()

            st.success("Live data updated successfully!")
            st.rerun()

        except Exception as e:
            st.error(f"Update failed: {e}")

if st.button("🔄 Refresh Dashboard"):
    load_data.clear()
    st.rerun()
    if st.button("🔄 Refresh Dashboard"):
     load_data.clear()
    st.rerun()

if st.button("Run All Agents 🤖"):
    with st.spinner("Running all agents..."):
        try:
            import sys

            if str(BASE_DIR) not in sys.path:
                sys.path.insert(0, str(BASE_DIR))

            from agent_system import AgentSystem

            agent_system = AgentSystem()
            agent_system.run_all_agents()

            st.success("All 4 agents executed successfully!")
            st.subheader("🤖 Agent Reports")

            with st.expander("🌤️ Weather Agent Report", expanded=True):
                st.write(agent_system.weather_agent.get_weather_report())

            with st.expander("🌫️ AQI Agent Report"):
                st.write(agent_system.aqi_agent.get_aqi_report())

            with st.expander("☀️ UV Agent Report"):
                st.write(agent_system.uv_agent.get_uv_report())

            with st.expander("📅 Forecast Agent Report"):
                st.write(agent_system.forecast_agent.get_forecast_report())
        

        except Exception as e:
            st.error(f"Agent execution failed: {e}")


# =====================================
# 4. CURRENT WEATHER
# =====================================

st.header("🌡️ Current Weather")

col1, col2, col3, col4 = st.columns(4)

col1.metric(
    "Temperature",
    f"{weather.get('temperature', 'N/A')} °C"
)

col2.metric(
    "Feels Like",
    f"{weather.get('feels_like', 'N/A')} °C"
)

col3.metric(
    "Humidity",
    f"{weather.get('humidity', 'N/A')} %"
)

col4.metric(
    "Wind Speed",
    f"{weather.get('wind_speed', 'N/A')} m/s"
)

st.write("**Weather Condition:**",
         weather.get("description", "N/A"))

st.write("**Pressure:**",
         weather.get("pressure", "N/A"), "hPa")


# =====================================
# 5. AIR QUALITY
# =====================================

st.header("🌫️ Air Quality Information")

aqi_value = aqi.get("value")


def get_aqi_category(value):

    if value is None:
        return "Unavailable"

    if value <= 50:
        return "Good"
    elif value <= 100:
        return "Moderate"
    elif value <= 150:
        return "Unhealthy for Sensitive Groups"
    elif value <= 200:
        return "Unhealthy"
    elif value <= 300:
        return "Very Unhealthy"
    else:
        return "Hazardous"


aqi_col1, aqi_col2 = st.columns(2)

aqi_col1.metric("US AQI", aqi_value if aqi_value is not None else "N/A")

aqi_col2.metric(
    "Air Quality Category",
    get_aqi_category(aqi_value)
)

pollutants = {
    "PM2.5": aqi.get("pm2_5"),
    "PM10": aqi.get("pm10"),
    "Carbon Monoxide": aqi.get("carbon_monoxide"),
    "Nitrogen Dioxide": aqi.get("nitrogen_dioxide"),
    "Sulphur Dioxide": aqi.get("sulphur_dioxide"),
    "Ozone": aqi.get("ozone")
}

st.subheader("Pollutant Levels")

pollutant_df = pd.DataFrame(
    list(pollutants.items()),
    columns=["Pollutant", "Value"]
)

st.dataframe(pollutant_df, use_container_width=True)


# =====================================
# 6. UV INDEX
# =====================================

st.header("☀️ UV Index Forecast")

uv_data = data.get("uv_forecast", [])


def get_uv_category(value):

    if value is None:
        return "Unavailable"
    elif value < 3:
        return "Low"
    elif value < 6:
        return "Moderate"
    elif value < 8:
        return "High"
    elif value < 11:
        return "Very High"
    else:
        return "Extreme"


if uv_data:

    uv_df = pd.DataFrame(uv_data)

    uv_df["uv_index"] = pd.to_numeric(
        uv_df["uv_index"], errors="coerce"
    )

    uv_col1, uv_col2 = st.columns(2)

    first_uv = uv_df.iloc[0]["uv_index"]

    uv_col1.metric(
        "First Forecast UV Index",
        first_uv if pd.notna(first_uv) else "N/A"
    )

    uv_col2.metric(
        "UV Category",
        get_uv_category(first_uv)
    )

    st.line_chart(
        uv_df.set_index("time")["uv_index"]
    )

else:
    st.warning("UV forecast data unavailable.")


# =====================================
# 7. WEATHER FORECAST
# =====================================

st.header("📅 Weather Forecast")

forecast_data = data.get("weather_forecast", [])

if forecast_data:

    forecast_df = pd.DataFrame(forecast_data)

    st.dataframe(
        forecast_df,
        use_container_width=True
    )

    st.subheader("Temperature Forecast")

    chart_df = forecast_df[
        ["datetime", "temperature"]
    ].copy()

    chart_df["temperature"] = pd.to_numeric(
        chart_df["temperature"], errors="coerce"
    )

    st.line_chart(
        chart_df.set_index("datetime")
    )

else:
    st.warning("Weather forecast data unavailable.")


# =====================================
# 8. AQI FORECAST
# =====================================

st.header("📊 AQI Forecast")

aqi_forecast = data.get("aqi_forecast", [])

if aqi_forecast:

    aqi_df = pd.DataFrame(aqi_forecast)

    aqi_df["us_aqi"] = pd.to_numeric(
        aqi_df["us_aqi"], errors="coerce"
    )

    st.line_chart(
        aqi_df.set_index("time")["us_aqi"]
    )

else:
    st.warning("AQI forecast data unavailable.")


# =====================================
# 9. SYSTEM STATUS
# =====================================

st.header("🤖 Agent System Status")

status_col1, status_col2, status_col3, status_col4 = st.columns(4)

status_col1.success("Weather Agent: Ready")
status_col2.success("AQI Agent: Ready")
status_col3.success("UV Agent: Ready")
status_col4.success("Forecast Agent: Ready")


st.divider()

st.caption("Agent Weather Project | Data Science")
