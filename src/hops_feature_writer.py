"""Write one staged AgentWeather frame inside a managed Hopsworks job."""

import argparse
import json
from tempfile import TemporaryDirectory

import hopsworks
import pandas as pd


def main():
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
    group.insert(frame, operation="upsert", wait=True)


if __name__ == "__main__":
    main()
