"""Write one staged AgentWeather frame inside a managed Hopsworks job."""

import argparse
import json
import time
from tempfile import TemporaryDirectory

import pandas as pd


def _is_transient(error: Exception) -> bool:
    if isinstance(error, (OSError, ConnectionError, TimeoutError)):
        return True
    message = str(error).lower()
    markers = (
        "hdfs", "deltalake", "delta table", "result value -1", "timeout",
        "timed out", "temporar", "connection reset", "http 429", "http 502",
        "http 503", "status 429", "status 502", "status 503",
    )
    return any(marker in message for marker in markers)


def _insert_with_retry(group, frame, max_attempts: int = 3, base_delay: float = 15.0):
    """Retry transient Delta/HDFS upsert errors; fail fast on schema errors."""
    last_error: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            group.insert(frame, operation="upsert", wait=True)
            return
        except Exception as error:
            last_error = error
            if not _is_transient(error):
                raise
        if attempt < max_attempts:
            delay = base_delay * attempt
            print(f"Transient feature insert failure ({last_error}); retrying in {delay:.0f}s.")
            time.sleep(delay)
    raise RuntimeError(f"Feature insert failed after {max_attempts} attempts: {last_error}") from last_error


def main():
    import hopsworks

    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", required=True)
    args = parser.parse_args()
    project = hopsworks.login()
    datasets = project.get_dataset_api()
    with TemporaryDirectory() as directory:
        spec_path = datasets.download(f"{args.stage}/request.json", local_path=directory)
        frame_path = datasets.download(f"{args.stage}/frame.csv", local_path=directory)
        with open(spec_path, encoding="utf-8") as stream:
            spec = json.load(stream)
        frame = pd.read_csv(frame_path, keep_default_na=False, na_values=[""])
    group = project.get_feature_store().get_or_create_feature_group(
        name=spec["name"], version=1, primary_key=spec["primary_key"],
        event_time=spec["event_time"], description=spec["description"],
        statistics_config=False,
    )
    _insert_with_retry(group, frame)


if __name__ == "__main__":
    main()
