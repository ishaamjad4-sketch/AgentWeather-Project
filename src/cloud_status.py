"""Read-only readiness check for the AgentWeather Hopsworks project."""

import argparse
import json


def summarize(project, expected_groups, model_name):
    """Inspect registry metadata without creating or updating resources."""
    groups = project.get_feature_store().get_feature_groups()
    available = {(group.name, group.version) for group in groups}
    registry = project.get_model_registry()
    models = registry.get_models(name=model_name)
    return {
        "project": project.name,
        "feature_groups": [
            {"name": name, "version": version, "present": (name, version) in available}
            for name, version in expected_groups
        ],
        "registered_model_versions": len(models or []),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        from src.cloud_runner import HISTORY, LIVE, RECORDS, PROTOCOL_MODEL_NAME, connect

        project = connect()
        result = summarize(project, [(HISTORY, 1), (LIVE, 1), (RECORDS, 1)], PROTOCOL_MODEL_NAME)
    except Exception as error:
        # Service errors can include request details. Keep them out of logs.
        print(json.dumps({"status": "unavailable", "error_type": type(error).__name__}))
        return 2
    ready = all(group["present"] for group in result["feature_groups"]) and result["registered_model_versions"] > 0
    result["status"] = "ready" if ready else "bootstrap_required"
    print(json.dumps(result, indent=2))
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
