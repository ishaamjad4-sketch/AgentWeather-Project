import json
from pathlib import Path


# ==========================================
# 1. PROJECT PATHS
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"


# ==========================================
# 2. LOAD JSON FILES
# ==========================================

def load_json_files():

    data = {}

    for file_path in DATA_DIR.glob("*.json"):

        try:
            with open(file_path, "r", encoding="utf-8") as file:
                data[file_path.stem] = json.load(file)

            print(f"{file_path.name}: Loaded successfully")

        except Exception as e:
            print(f"{file_path.name}: Error - {e}")

    return data


# ==========================================
# 3. PROCESS WEATHER DATA
# ==========================================

def process_weather_data(raw_data):

    # CURRENT WEATHER
    current = raw_data.get("weather_current", {})
    current_main = current.get("main", {})
    current_weather_list = current.get("weather", [])

    current_weather = current_weather_list[0] if current_weather_list else {}

    weather = {
        "city": current.get("name"),
        "temperature": current_main.get("temp"),
        "feels_like": current_main.get("feels_like"),
        "humidity": current_main.get("humidity"),
        "pressure": current_main.get("pressure"),
        "description": current_weather.get("description"),
        "wind_speed": current.get("wind", {}).get("speed")
    }

    # AQI DATA - OPEN METEO
    aqi_response = raw_data.get("aqi_data", {})
    current_aqi = aqi_response.get("current", {})

    aqi = {
        "value": current_aqi.get("us_aqi"),
        "pm2_5": current_aqi.get("pm2_5"),
        "pm10": current_aqi.get("pm10"),
        "carbon_monoxide": current_aqi.get("carbon_monoxide"),
        "nitrogen_dioxide": current_aqi.get("nitrogen_dioxide"),
        "sulphur_dioxide": current_aqi.get("sulphur_dioxide"),
        "ozone": current_aqi.get("ozone"),
        "location": {
            "latitude": aqi_response.get("latitude"),
            "longitude": aqi_response.get("longitude")
        },
        "time": current_aqi.get("time")
    }

    # AQI HOURLY FORECAST
    aqi_hourly = aqi_response.get("hourly", {})
    aqi_forecast = []

    for time, value, pm25, pm10 in zip(
        aqi_hourly.get("time", []),
        aqi_hourly.get("us_aqi", []),
        aqi_hourly.get("pm2_5", []),
        aqi_hourly.get("pm10", [])
    ):

        aqi_forecast.append({
            "time": time,
            "us_aqi": value,
            "pm2_5": pm25,
            "pm10": pm10
        })

    # UV FORECAST
    uv_response = raw_data.get("uv_forecast", {})
    hourly = uv_response.get("hourly", {})

    uv_forecast = []

    for time, uv in zip(
        hourly.get("time", []),
        hourly.get("uv_index", [])
    ):

        uv_forecast.append({
            "time": time,
            "uv_index": uv
        })

    # WEATHER FORECAST
    forecast_response = raw_data.get("weather_forecast", {})
    forecast = []

    for item in forecast_response.get("list", []):

        main = item.get("main", {})
        weather_list = item.get("weather", [])

        description = (
            weather_list[0].get("description")
            if weather_list else None
        )

        forecast.append({
            "datetime": item.get("dt_txt"),
            "temperature": main.get("temp"),
            "feels_like": main.get("feels_like"),
            "humidity": main.get("humidity"),
            "description": description,
            "wind_speed": item.get("wind", {}).get("speed"),
            "rain_probability": item.get("pop")
        })

    # LOCATION CHECK
    weather_city = weather.get("city")

    weather_coordinates = current.get("coord", {})
    weather_lat = weather_coordinates.get("lat")
    weather_lon = weather_coordinates.get("lon")

    aqi_lat = aqi_response.get("latitude")
    aqi_lon = aqi_response.get("longitude")

    location_matches = (
        weather_lat is not None
        and weather_lon is not None
        and aqi_lat is not None
        and aqi_lon is not None
        and abs(weather_lat - aqi_lat) < 0.1
        and abs(weather_lon - aqi_lon) < 0.1
    )

    if not location_matches:
        print("\nWARNING: Weather and AQI coordinates do not match!")
        print("Weather city:", weather_city)
        print("Weather coordinates:", weather_lat, weather_lon)
        print("AQI coordinates:", aqi_lat, aqi_lon)

    # RETURN PROCESSED DATA
    return {
        "weather_current": weather,
        "aqi": aqi,
        "aqi_forecast": aqi_forecast,
        "uv_forecast": uv_forecast,
        "weather_forecast": forecast,
        "location_matches": location_matches
    }


# ==========================================
# 4. MAIN EXECUTION
# ==========================================

if __name__ == "__main__":

    raw_data = load_json_files()

    processed_data = process_weather_data(raw_data)

    print("\n========== PROCESSED WEATHER DATA ==========")

    print("\nCURRENT WEATHER:")
    print(processed_data["weather_current"])

    print("\nAQI DATA:")
    print(processed_data["aqi"])

    print("\nAQI FORECAST:")
    print("Total records:", len(processed_data["aqi_forecast"]))
    print(processed_data["aqi_forecast"][:3])

    print("\nUV FORECAST:")
    print("Total records:", len(processed_data["uv_forecast"]))
    print(processed_data["uv_forecast"][:3])

    print("\nWEATHER FORECAST:")
    print("Total records:", len(processed_data["weather_forecast"]))
    print(processed_data["weather_forecast"][:3])

    print("\nLocation matches:",
          processed_data["location_matches"])

    # SAVE PROCESSED DATA
    OUTPUT_FILE = DATA_DIR / "processed_weather.json"

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(processed_data, file, indent=4)

    print("\nProcessed data saved successfully!")
    print("File location:", OUTPUT_FILE)


def process_and_save_data():
    raw_data = load_json_files()
    processed_data = process_weather_data(raw_data)

    output_file = DATA_DIR / "processed_weather.json"

    with open(output_file, "w", encoding="utf-8") as file:
        json.dump(processed_data, file, indent=4)

    print("Processed data saved successfully!")
    return processed_data