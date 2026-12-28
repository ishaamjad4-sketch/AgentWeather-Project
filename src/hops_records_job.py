"""Import staged live features and agent records inside Hopsworks."""

import json
from tempfile import TemporaryDirectory

import hopsworks
import pandas as pd


def main():
    project = hopsworks.login()
    fs = project.get_feature_store()
    datasets = project.get_dataset_api()
    with TemporaryDirectory() as directory:
        base = "Resources/agentweather_bootstrap"
        live_path = datasets.download(f"{base}/live_features.csv", local_path=directory)
        records_path = datasets.download(f"{base}/records.json", local_path=directory)
        live = pd.read_csv(live_path)
        timestamps = pd.to_datetime(live.pop("timestamp")).dt.tz_localize("Asia/Karachi")
        milliseconds = timestamps.dt.tz_convert("UTC").astype("datetime64[ns, UTC]").astype("int64") // 1_000_000
        for column in live:
            live[column] = pd.to_numeric(live[column], errors="coerce").astype("float64")
        live.insert(0, "timestamp_ms", milliseconds)
        live.insert(0, "location_id", "Gujranwala:32.1877:74.1945")
        group = fs.get_or_create_feature_group(
            name="agentweather_live_features", version=1,
            primary_key=["location_id", "timestamp_ms"], event_time="timestamp_ms",
            description="AgentWeather hourly features", statistics_config=False,
        )
        group.insert(live, operation="upsert", wait=True)
        with open(records_path, encoding="utf-8") as stream:
            records = json.load(stream)
        group = fs.get_or_create_feature_group(
            name="agentweather_records", version=1, primary_key=["record_id"],
            event_time="event_time_ms", description="Forecast ledger, observations and agent logs",
            statistics_config=False,
        )
        group.insert(pd.DataFrame(records), operation="upsert", wait=True)


if __name__ == "__main__":
    main()
