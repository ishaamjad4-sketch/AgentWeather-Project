"""Run inside Hopsworks to write staged hourly history to the feature store."""

import pandas as pd
import hopsworks
from tempfile import TemporaryDirectory


def main():
    project = hopsworks.login()
    with TemporaryDirectory() as directory:
        path = project.get_dataset_api().download(
            "Resources/agentweather_bootstrap/training_features.csv",
            local_path=directory,
        )
        frame = pd.read_csv(path)
    timestamps = pd.to_datetime(frame.pop("timestamp"))
    if timestamps.dt.tz is None:
        timestamps = timestamps.dt.tz_localize("Asia/Karachi")
    milliseconds = timestamps.dt.tz_convert("UTC").astype("datetime64[ns, UTC]").astype("int64") // 1_000_000
    for column in frame:
        frame[column] = pd.to_numeric(frame[column], errors="coerce").astype("float64")
    frame.insert(0, "timestamp_ms", milliseconds)
    frame.insert(0, "location_id", "Gujranwala:32.1877:74.1945")
    group = project.get_feature_store().get_or_create_feature_group(
        name="agentweather_history",
        version=1,
        primary_key=["location_id", "timestamp_ms"],
        event_time="timestamp_ms",
        description="AgentWeather hourly features",
        statistics_config=False,
    )
    group.insert(frame, operation="upsert", wait=True)


if __name__ == "__main__":
    main()
