import json
import requests
from src.config import (
    CITY,
    COUNTRY,
    DATA_DIR,
    LATITUDE,
    LONGITUDE,
    OPENWEATHER_API_KEY,
    TIMEZONE,
)


# ==========================================
# 1. PROJECT CONFIGURATION
# ==========================================

print("\n========== AGENT WEATHER ==========")
print("OpenWeather key loaded:", bool(OPENWEATHER_API_KEY))
print("City:", CITY)
print("===================================\n")


# ==========================================
# 2. SAVE JSON FUNCTION
# ==========================================

def save_json(filename, data):

    file_path = DATA_DIR / filename

    with open(file_path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False)

    print("Saved:", file_path.name)


# ==========================================
# 3. OPENWEATHER API
# ==========================================

def fetch_weather():

    if not OPENWEATHER_API_KEY:
        print("\nOPENWEATHER FAILED: API key missing")
        return False

    print("\nFetching OpenWeather data...")

    try:

        current_url = "https://api.openweathermap.org/data/2.5/weather"

        forecast_url = "https://api.openweathermap.org/data/2.5/forecast"

        params = {
            "q": f"{CITY},{COUNTRY}",
            "appid": OPENWEATHER_API_KEY,
            "units": "metric"
        }

        # Current Weather

        response = requests.get(
            current_url,
            params=params,
            timeout=20
        )

        if not response.ok:
            print("Current Weather Error:", response.status_code)
            print(response.text[:500])
            return False

        current_data = response.json()

        if current_data.get("cod") != 200:
            print("Current Weather API Error:", current_data)
            return False

        save_json("weather_current.json", current_data)

        # Weather Forecast

        response = requests.get(
            forecast_url,
            params=params,
            timeout=20
        )

        if not response.ok:
            print("Forecast Error:", response.status_code)
            print(response.text[:500])
            return False

        forecast_data = response.json()

        if forecast_data.get("cod") != "200":
            print("Forecast API Error:", forecast_data)
            return False

        save_json("weather_forecast.json", forecast_data)

        print("OpenWeather: SUCCESS")
        return True

    except requests.exceptions.RequestException as error:
        print("OpenWeather Connection Error:", error)
        return False

    except Exception as error:
        print("OpenWeather Unexpected Error:", error)
        return False


# ==========================================
# 4. AQI API FROM OPEN-METEO
# ==========================================

def fetch_aqi():
    print("\nFetching AQI data from Open-Meteo...")

    url = "https://air-quality-api.open-meteo.com/v1/air-quality"

    params = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "current": "us_aqi,pm2_5,pm10,carbon_monoxide,nitrogen_dioxide,sulphur_dioxide,ozone",
        "hourly": "us_aqi,pm2_5,pm10",
        "forecast_hours": 24,
        "timezone": TIMEZONE
    }

    try:
        response = requests.get(url, params=params, timeout=30)
        response.raise_for_status()

        aqi_data = response.json()

        if "current" not in aqi_data:
            print("AQI data missing from API response.")
            return False

        print("AQI Location Coordinates:",
              aqi_data.get("latitude"),
              aqi_data.get("longitude"))

        print("Current US AQI:",
              aqi_data["current"].get("us_aqi"))

        save_json("aqi_data.json", aqi_data)

        print("Open-Meteo AQI: SUCCESS")
        return True

    except requests.exceptions.RequestException as e:
        print("AQI API Error:", e)
        return False
    except Exception as e:
        print("AQI Error:", e)
        return False
# ==========================================
# 5. OPEN-METEO UV API
# ==========================================

def fetch_uv():

    print("\nFetching UV Index from Open-Meteo...")

    try:

        url = "https://api.open-meteo.com/v1/forecast"

        params = {
            "latitude": LATITUDE,
            "longitude": LONGITUDE,
            "hourly": "uv_index",
            "forecast_hours": 24,
            "timezone": TIMEZONE
        }

        response = requests.get(
            url,
            params=params,
            timeout=20
        )

        if not response.ok:
            print("Open-Meteo Status:", response.status_code)
            print(response.text[:500])
            return False

        uv_data = response.json()

        if "hourly" not in uv_data:
            print("UV API returned unexpected data")
            return False

        save_json("uv_forecast.json", uv_data)

        print("Open-Meteo UV: SUCCESS")
        return True

    except requests.exceptions.RequestException as error:
        print("Open-Meteo Connection Error:", error)
        return False

    except Exception as error:
        print("Open-Meteo Unexpected Error:", error)
        return False


# ==========================================
# 6. MAIN FUNCTION
# ==========================================

def main():

    print("\nStarting AgentWeather data collection...\n")

    results = {}

    results["OpenWeather"] = fetch_weather()

    results["AQI-Open-Meteo"] = fetch_aqi()

    results["Open-Meteo UV"] = fetch_uv()

    print("\n========== FINAL RESULTS ==========")

    for api_name, status in results.items():

        if status:
            print(api_name, ": SUCCESS")
        else:
            print(api_name, ": FAILED")

    successful = sum(results.values())
    all_sources_ok = successful == len(results)

    print("\nSuccessful APIs:", successful, "/ 3")

    print("Data collection process finished.")

    if all_sources_ok:
        from src.data_processor import process_and_save_data

        process_and_save_data()
    else:
        print("Processed snapshot was not updated because one or more sources failed.")

    print("===================================\n")
    return all_sources_ok


# ==========================================
# 7. RUN PROGRAM
# ==========================================

if __name__ == "__main__":
    main()
