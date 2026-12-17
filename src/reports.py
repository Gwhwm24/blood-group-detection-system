"""Local CSV and PDF reporting. Reports never call an external service."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Sequence, TYPE_CHECKING

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from src.config import DISCLAIMER

if TYPE_CHECKING:
    from src.database import Database


CSV_COLUMNS = (
    "test_id",
    "created_at",
    "input_type",
    "sample_label",
    "anti_a",
    "anti_b",
    "anti_d",
    "blood_group",
    "confidence",
    "status",
    "quality_message",
    "pipeline_version",
)


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _rows_for_export(database: "Database", test_ids: Sequence[str] | None) -> list[dict[str, object]]:
    history = database.list_history(limit=10_000)
    if test_ids:
        allowed = set(test_ids)
        history = [row for row in history if row["test_id"] in allowed]
    rows: list[dict[str, object]] = []
    for header in history:
        detail = database.get_test_detail(str(header["test_id"]))
        if detail is None:
            continue
        decisions = {item["reagent"]: item["decision"] for item in detail["observations"]}
        rows.append(
            {
                "test_id": detail["test_id"],
                "created_at": detail["created_at"],
                "input_type": detail["input_type"],
                "sample_label": detail["sample_label"] or "",
                "anti_a": decisions.get("anti_a", "invalid"),
                "anti_b": decisions.get("anti_b", "invalid"),
                "anti_d": decisions.get("anti_d", "invalid"),
                "blood_group": detail["blood_group"] or "",
                "confidence": f"{float(detail['confidence']):.3f}",
                "status": detail["decision_status"],
                "quality_message": detail["quality_message"],
                "pipeline_version": detail["pipeline_version"],
            }
        )
    return rows


def export_csv(
    database: "Database", destination: Path, test_ids: Sequence[str] | None = None
) -> Path:
    """Write a UTF-8 CSV with one immutable snapshot row per selected test."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(_rows_for_export(database, test_ids))
    return destination


def _write_wrapped(
    pdf: canvas.Canvas, text: str, x: float, y: float, max_width: float, font_size: float = 9
) -> float:
    """Draw simple word-wrapped text and return the next baseline."""
    pdf.setFont("Helvetica", font_size)
    words = text.split()
    line = ""
    for word in words:
        candidate = f"{line} {word}".strip()
        if line and stringWidth(candidate, "Helvetica", font_size) > max_width:
            pdf.drawString(x, y, line)
            y -= font_size + 3
            line = word
        else:
            line = candidate
    if line:
        pdf.drawString(x, y, line)
        y -= font_size + 3
    return y


def _draw_image(
    pdf: canvas.Canvas, image_path: Path, x: float, y_top: float, max_width: float, max_height: float
) -> float:
    if not image_path.exists():
        return y_top
    image = ImageReader(str(image_path))
    image_width, image_height = image.getSize()
    scale = min(max_width / image_width, max_height / image_height)
    drawn_width, drawn_height = image_width * scale, image_height * scale
    pdf.drawImage(
        image,
        x,
        y_top - drawn_height,
        width=drawn_width,
        height=drawn_height,
        preserveAspectRatio=True,
        mask="auto",
    )
    return y_top - drawn_height


def generate_pdf_report(database: "Database", test_id: str, destination: Path) -> Path:
    """Generate a compact, local project record for one stored processing run."""
    detail = database.get_test_detail(test_id)
    if detail is None:
        raise KeyError(f"Unknown test ID: {test_id}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(destination), pagesize=A4, pageCompression=1)
    page_width, page_height = A4
    margin = 42
    y = page_height - margin

    pdf.setTitle(f"Blood group prototype report - {test_id}")
    pdf.setFillColor(colors.HexColor("#143642"))
    pdf.setFont("Helvetica-Bold", 17)
    pdf.drawString(margin, y, "AUTOMATED BLOOD GROUP DETECTOR")
    y -= 25
    pdf.setFillColor(colors.black)
    y = _write_wrapped(pdf, DISCLAIMER, margin, y, page_width - 2 * margin, 8)
    y -= 7

    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(margin, y, "Processing summary")
    y -= 16
    summary = (
        ("Test ID", detail["test_id"]),
        ("Captured", detail["created_at"]),
        ("Input", detail["input_type"]),
        ("Prepared-sample label", detail["sample_label"] or "-"),
        ("Final group", detail["blood_group"] or "No result"),
        ("Prototype confidence", f"{float(detail['confidence']):.2f}"),
        ("Status", detail["decision_status"].upper()),
        ("Image quality", detail["quality_status"].upper()),
        ("Pipeline / ROI template", f"{detail['pipeline_version']} / {detail['roi_template_version']}"),
    )
    for label, value in summary:
        pdf.setFont("Helvetica-Bold", 9)
        pdf.drawString(margin, y, f"{label}:")
        pdf.setFont("Helvetica", 9)
        y = _write_wrapped(pdf, str(value), margin + 132, y, page_width - margin - 132, 9)
        y -= 2

    if detail["quality_message"]:
        pdf.setFillColor(colors.HexColor("#8A3B12"))
        y = _write_wrapped(
            pdf,
            f"Quality note: {detail['quality_message']}",
            margin,
            y,
            page_width - 2 * margin,
            9,
        )
        pdf.setFillColor(colors.black)
    y -= 4

    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(margin, y, "Reaction observations")
    y -= 14
    pdf.setFillColor(colors.HexColor("#E8F1F3"))
    pdf.rect(margin, y - 13, page_width - 2 * margin, 15, fill=1, stroke=0)
    pdf.setFillColor(colors.black)
    headers = (("Reagent", margin + 4), ("Decision", margin + 120), ("Score", margin + 240), ("Confidence", margin + 340))
    pdf.setFont("Helvetica-Bold", 8)
    for label, x in headers:
        pdf.drawString(x, y - 3, label)
    y -= 27
    for observation in detail["observations"]:
        pdf.setFont("Helvetica", 9)
        pdf.drawString(margin + 4, y, str(observation["reagent"]).replace("_", "-").upper())
        pdf.drawString(margin + 120, y, str(observation["decision"]).upper())
        pdf.drawString(margin + 240, y, f"{float(observation['score']):.3f}")
        pdf.drawString(margin + 340, y, f"{float(observation['confidence']):.3f}")
        y -= 15

    y -= 2
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(margin, y, "Original and annotated evidence")
    y -= 10
    image_map = {item["image_kind"]: item["path"] for item in detail["images"]}
    original = database.safe_data_path(image_map["original"]) if "original" in image_map else None
    annotated = database.safe_data_path(image_map["annotated"]) if "annotated" in image_map else None
    image_top = y
    if original:
        _draw_image(pdf, original, margin, image_top, 245, 180)
    if annotated:
        _draw_image(pdf, annotated, margin + 270, image_top, 245, 180)
    pdf.setFont("Helvetica", 7)
    pdf.drawString(margin, image_top - 190, "Original image")
    pdf.drawString(margin + 270, image_top - 190, "Annotated ROI image")

    pdf.showPage()
    y = page_height - margin
    pdf.setFillColor(colors.HexColor("#143642"))
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(margin, y, f"Evidence detail - {test_id}")
    pdf.setFillColor(colors.black)
    y -= 25
    for observation in detail["observations"]:
        pdf.setFont("Helvetica-Bold", 10)
        pdf.drawString(margin, y, str(observation["reagent"]).replace("_", "-").upper())
        y -= 13
        feature_text = ", ".join(
            f"{name}={value:.4g}" if isinstance(value, float) else f"{name}={value}"
            for name, value in observation["features"].items()
        ) or "No features: image-quality gate failed."
        y = _write_wrapped(pdf, feature_text, margin + 10, y, page_width - 2 * margin - 10, 8)
        y -= 7
    if detail["notes"]:
        pdf.setFont("Helvetica-Bold", 10)
        pdf.drawString(margin, y, "Operator notes")
        y -= 13
        y = _write_wrapped(pdf, detail["notes"], margin + 10, y, page_width - 2 * margin - 10, 9)
    if detail["reviews"]:
        y -= 5
        pdf.setFont("Helvetica-Bold", 10)
        pdf.drawString(margin, y, "Review audit")
        y -= 13
        for review in detail["reviews"]:
            y = _write_wrapped(
                pdf,
                f"{review['reviewed_at']} - {review['action']} by "
                f"{review['reviewer_label'] or 'unspecified'}: {review['notes']}",
                margin + 10,
                y,
                page_width - 2 * margin - 10,
                8,
            )
            y -= 3
    pdf.setFont("Helvetica-Oblique", 7)
    pdf.drawString(margin, 24, f"Generated locally at {_utc_timestamp()} | Prototype record, not a clinical report.")
    pdf.save()
    return destination

