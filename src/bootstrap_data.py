"""Seed training history from the repository's validated air backfill."""
import shutil
from pathlib import Path


def seed_history(data_dir: Path) -> bool:
    """Copy the bundled history if no local history exists. Return whether it exists."""
    destination = data_dir / "training_features.csv"
    if destination.exists():
        return True
    source = data_dir / "air_backfill" / "training_features_air_backfill.csv"
    if not source.is_file():
        return False
    data_dir.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".csv.tmp")
    shutil.copyfile(source, temporary)
    temporary.replace(destination)
    return True
