"""Copy the active trained run into the bundle used by the hosted dashboard."""
import json
import shutil

from src.config import BASE_DIR
from src.hourly_models import REGISTRY


def export_bundle(registry=REGISTRY, bundle=BASE_DIR / "dashboard" / "model_registry") -> str:
    run_id = json.loads((registry / "current.json").read_text(encoding="utf-8"))["run_id"]
    source = registry / "runs" / run_id
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    missing = [m for m, info in manifest["metrics"].items() if "test_scores" not in info]
    if manifest.get("protocol_version") != 2 or missing:
        raise ValueError("The active run predates the current protocol. Train a new run first.")
    shutil.rmtree(bundle / "runs", ignore_errors=True)
    shutil.copytree(source, bundle / "runs" / run_id)
    (bundle / "current.json").write_text(json.dumps({"run_id": run_id}), encoding="utf-8")
    return run_id


if __name__ == "__main__":
    print(f"Exported run {export_bundle()}")
