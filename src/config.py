"""Shared configuration for the AgentWeather scripts."""

import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(BASE_DIR / ".env")

CITY = os.getenv("CITY", "Gujranwala").strip()
COUNTRY = os.getenv("COUNTRY", "PK").strip()
LATITUDE = float(os.getenv("LATITUDE", "32.1877"))
LONGITUDE = float(os.getenv("LONGITUDE", "74.1945"))
TIMEZONE = os.getenv("TIMEZONE", "Asia/Karachi").strip()
OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY", "").strip().strip('"').strip("'")
