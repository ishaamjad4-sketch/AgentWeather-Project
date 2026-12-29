"""Stage feature frames and execute writes inside Hopsworks."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4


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
    execution = job.run(args=f"--stage {stage}", await_termination=True)
    if not execution.success:
        raise RuntimeError("Managed feature write failed; inspect the Hopsworks job execution.")
