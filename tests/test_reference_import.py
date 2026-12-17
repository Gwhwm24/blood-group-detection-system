from __future__ import annotations

import csv

from src.database import Database
from src.reference_import import import_approved_csv


def test_reviewed_reference_import_is_local_and_deduplicated(settings) -> None:
    database = Database(settings)
    database.initialize()
    source = settings.reference_imports_dir / "approved.csv"
    with source.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "source_title", "publisher", "source_url", "accessed_at", "license_notes",
                "local_snapshot_path", "reviewer", "review_status", "topic", "key",
                "value", "unit", "notes",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "source_title": "Local methodology note",
                "publisher": "Research lab",
                "source_url": "https://example.invalid/method",
                "accessed_at": "2026-12-02",
                "license_notes": "Approved for project background use",
                "local_snapshot_path": "methodology.pdf",
                "reviewer": "Supervisor",
                "review_status": "approved",
                "topic": "terminology",
                "key": "agglutination",
                "value": "Clustered reaction pattern",
                "unit": "",
                "notes": "Informational only",
            }
        )
    source_id, inserted, manifest = import_approved_csv(database, source)
    assert source_id > 0
    assert inserted == 1
    assert manifest.exists()
    _, duplicate_inserted, _ = import_approved_csv(database, source)
    assert duplicate_inserted == 0
    assert len(database.reference_records()) == 1

