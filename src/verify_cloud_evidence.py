"""Read cloud records for completed drift-triggered training provenance."""
import json
import os

from src.cloud_runner import LOCATION, RECORDS, connect


def matching_records(frame):
    records = []
    for payload in frame.loc[(frame["location_id"] == LOCATION) &
                             (frame["kind"] == "retraining_request"), "payload"]:
        try:
            record = json.loads(payload)
        except (ValueError, TypeError):
            continue
        if (record.get("status") == "completed" and record.get("trigger") == "drift"
                and record.get("request_time") and record.get("previous_run_id")
                and record.get("run_id") and record.get("trigger_metrics")):
            records.append(record)
    return records


def main():
    project = connect()
    frame = project.get_feature_store().get_feature_group(RECORDS, version=1).read(dataframe_type="pandas")
    matches = matching_records(frame)
    message = (f"Completed drift-triggered records with provenance: {len(matches)}. "
               + ("Verified." if matches else "Unconfirmed."))
    print(message)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
            stream.write("### Cloud drift evidence\n\n" + message + "\n")


if __name__ == "__main__":
    main()
