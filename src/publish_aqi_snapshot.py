"""Publish a compact, public summary of prospective AQI results."""
import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path


def export_snapshot(source: Path, destination: Path, origin: str) -> None:
    summary = json.loads((source / "status.json").read_text(encoding="utf-8"))
    for key in ("forecast_rows", "matched_rows", "scored_origin_days"):
        if key not in summary:
            raise ValueError(f"Missing summary field: {key}")
    with (source / "scores.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = [field for field in ("model_id", "lead", "model", "pairs", "rmse", "mae", "r2")
                  if field in (reader.fieldnames or [])]
        rows = list(reader)
    if rows and not {"lead", "model", "rmse"}.issubset(fields):
        raise ValueError("Unexpected score format")
    summary = {key: summary[key] for key in ("forecast_rows", "matched_rows", "scored_origin_days", "scored_origins", "note") if key in summary}
    summary["published_at"] = datetime.now(timezone.utc).isoformat()
    summary["source"] = origin
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "status.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    with (destination / "scores.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields or ["model_id", "lead", "model", "pairs", "rmse", "mae", "r2"],
                                extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--origin", default="GitHub Actions")
    args = parser.parse_args()
    export_snapshot(args.source, args.destination, args.origin)


if __name__ == "__main__":
    main()
