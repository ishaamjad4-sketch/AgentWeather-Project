"""Stage feature frames and execute writes inside Hopsworks."""

import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4


def _run_with_retry(job, args: str, max_attempts: int = 3, base_delay: float = 20.0):
    """Run a managed job, retrying transient execution or job-level failures."""
    last_error: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            execution = job.run(args=args, await_termination=True)
            if execution.success:
                return execution
            last_error = RuntimeError("Managed job returned an unsuccessful execution.")
        except Exception as error:
            last_error = error
        if attempt < max_attempts:
            time.sleep(base_delay * attempt)
    raise RuntimeError(
        f"Managed feature write failed after {max_attempts} attempts: {last_error}"
    ) from last_error


def write_frame(project, frame, *, name, primary_key, event_time, description):
    datasets = project.get_dataset_api()
    base = "Resources/agentweather_writer"
    stage = f"{base}/{uuid4().hex}"
    for path in (base, stage):
        try:
            datasets.mkdir(path)
        except Exception:
            # The base directory may already exist. Upload reports real failures.
            if path == stage:
                raise
    script = datasets.upload(
        str(Path(__file__).with_name("hops_feature_writer.py")), base, overwrite=True
    )
    with TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "request.json").write_text(json.dumps({
            "name": name, "primary_key": primary_key, "event_time": event_time,
            "description": description,
        }), encoding="utf-8")
        frame.to_csv(root / "frame.csv", index=False)
        datasets.upload(str(root / "request.json"), stage, overwrite=False)
        datasets.upload(str(root / "frame.csv"), stage, overwrite=False)
    api = project.get_job_api()
    job = api.get_job("agentweather-cloud-writer")
    if job is None:
        config = api.get_configuration("PYTHON")
        config["appPath"] = script
        config["environmentName"] = "python-feature-pipeline"
        job = api.create_job(name="agentweather-cloud-writer", config=config)
    _run_with_retry(job, f"--stage {stage}")
    try:
        datasets.remove(stage)
    except Exception:
        # Cleanup is best-effort; a failed delete must not fail a completed write.
        pass
