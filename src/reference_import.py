"""Reviewed, offline CSV reference-data import with a reproducibility manifest."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from src.database import Database


REQUIRED_COLUMNS = {
    "source_title",
    "publisher",
    "source_url",
    "accessed_at",
    "license_notes",
    "review_status",
    "topic",
    "key",
    "value",
}


def import_approved_csv(database: Database, csv_path: Path) -> tuple[int, int, Path]:
    """Import a single-source, reviewer-approved CSV stored locally."""
    with csv_path.open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not rows or not rows[0]:
        raise ValueError("Reference import CSV is empty.")
    columns = set(rows[0])
    missing = REQUIRED_COLUMNS - columns
    if missing:
        raise ValueError(f"Reference CSV is missing columns: {', '.join(sorted(missing))}")
    first = rows[0]
    source = {
        "title": first["source_title"],
        "publisher": first["publisher"],
        "source_url": first["source_url"],
        "accessed_at": first["accessed_at"],
        "local_snapshot_path": first.get("local_snapshot_path", ""),
        "license_notes": first["license_notes"],
        "reviewer": first.get("reviewer", ""),
        "review_status": first["review_status"],
    }
    for row in rows:
        for source_column, source_value in (
            ("source_title", source["title"]),
            ("source_url", source["source_url"]),
        ):
            if row[source_column] != source_value:
                raise ValueError("Each offline import file must describe exactly one source.")
    records = [
        {
            "topic": row["topic"],
            "key": row["key"],
            "value": row["value"],
            "unit": row.get("unit", ""),
            "notes": row.get("notes", ""),
        }
        for row in rows
    ]
    source_id, inserted = database.import_reference_records(source, records)
    digest = hashlib.sha256(csv_path.read_bytes()).hexdigest()
    manifest = database.settings.reference_imports_dir / f"{csv_path.stem}_manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "filename": csv_path.name,
                "sha256": digest,
                "source_url": source["source_url"],
                "accessed_at": source["accessed_at"],
                "record_count": len(rows),
                "imported_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return source_id, inserted, manifest

