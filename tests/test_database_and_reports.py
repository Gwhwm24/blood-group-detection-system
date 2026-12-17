from __future__ import annotations

import csv

from src.database import Database
from src.preprocessing import write_image
from src.reports import export_csv, generate_pdf_report
from src.service import analyze_image
from tests.helpers import synthetic_card


def _save_fixture(database: Database, settings) -> str:
    image = synthetic_card(settings)
    outcome = analyze_image(image, settings)
    test_id = database.next_test_id()
    raw = settings.raw_images_dir / f"{test_id}_original.jpg"
    processed = settings.processed_images_dir / f"{test_id}_processed.png"
    annotated = settings.processed_images_dir / f"{test_id}_annotated.jpg"
    write_image(raw, image)
    write_image(processed, outcome.preprocessed.normalized)
    write_image(annotated, outcome.preprocessed.annotated)
    roi_paths = {}
    for reagent, roi in outcome.preprocessed.rois.items():
        path = settings.processed_images_dir / f"{test_id}_{reagent}_roi.png"
        write_image(path, roi)
        roi_paths[reagent] = path
    database.save_analysis(
        test_id=test_id,
        input_type="upload",
        sample_label="DEMO-001",
        operator_label="pytest",
        notes="Synthetic test-card image.",
        outcome=outcome,
        image_paths={"original": raw, "processed": processed, "annotated": annotated},
        roi_paths=roi_paths,
    )
    return test_id


def test_complete_run_persists_and_exports_csv_and_pdf(settings) -> None:
    database = Database(settings)
    database.initialize()
    test_id = _save_fixture(database, settings)
    detail = database.get_test_detail(test_id)
    assert detail is not None
    assert len(detail["observations"]) == 3
    assert len(detail["images"]) == 3
    assert all(image["color_format"] for image in detail["images"])
    assert all(image["captured_at"] for image in detail["images"])
    assert database.list_history()[0]["test_id"] == test_id

    csv_path = export_csv(database, settings.exports_dir / "history.csv")
    with csv_path.open(encoding="utf-8", newline="") as stream:
        records = list(csv.DictReader(stream))
    assert records[0]["test_id"] == test_id
    assert set(("anti_a", "anti_b", "anti_d")).issubset(records[0])

    pdf_path = generate_pdf_report(database, test_id, settings.exports_dir / "report.pdf")
    assert pdf_path.read_bytes().startswith(b"%PDF")
    assert pdf_path.stat().st_size > 1_000

