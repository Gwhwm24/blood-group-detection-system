"""Deterministic ABO/Rh decision table and result-status rules."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


VALID_DECISIONS = frozenset({"positive", "negative", "invalid"})

_DECISION_TABLE: dict[tuple[str, str, str], tuple[str, str, str]] = {
    ("negative", "negative", "negative"): ("O", "negative", "O-"),
    ("positive", "negative", "negative"): ("A", "negative", "A-"),
    ("negative", "positive", "negative"): ("B", "negative", "B-"),
    ("positive", "positive", "negative"): ("AB", "negative", "AB-"),
    ("negative", "negative", "positive"): ("O", "positive", "O+"),
    ("positive", "negative", "positive"): ("A", "positive", "A+"),
    ("negative", "positive", "positive"): ("B", "positive", "B+"),
    ("positive", "positive", "positive"): ("AB", "positive", "AB+"),
}


@dataclass(frozen=True)
class ClassificationResult:
    abo_group: str | None
    rh_status: str | None
    blood_group: str | None
    confidence: float
    decision_status: str
    message: str


def classify_reactions(
    decisions: Mapping[str, str],
    confidence: float,
    quality_status: str,
    review_confidence_threshold: float = 0.60,
) -> ClassificationResult:
    """Map exactly three reagent decisions to ABO/Rh without inference."""
    required = ("anti_a", "anti_b", "anti_d")
    normalized: dict[str, str] = {}
    for reagent in required:
        value = decisions.get(reagent, "invalid").strip().lower()
        normalized[reagent] = value if value in VALID_DECISIONS else "invalid"

    safe_confidence = max(0.0, min(1.0, float(confidence)))
    if quality_status == "fail":
        return ClassificationResult(
            None, None, None, safe_confidence, "invalid",
            "Image quality failed; no blood-group result was calculated.",
        )
    if "invalid" in normalized.values():
        return ClassificationResult(
            None, None, None, safe_confidence, "invalid",
            "At least one reaction area is invalid; review the image and capture setup.",
        )

    key = tuple(normalized[reagent] for reagent in required)
    abo, rh, blood_group = _DECISION_TABLE[key]
    if quality_status == "warning" or safe_confidence < review_confidence_threshold:
        return ClassificationResult(
            abo, rh, blood_group, safe_confidence, "review",
            "Technically classifiable but requires operator review.",
        )
    return ClassificationResult(
        abo, rh, blood_group, safe_confidence, "accepted",
        "All reaction areas passed the configured quality and confidence rules.",
    )


def decision_table() -> dict[tuple[str, str, str], tuple[str, str, str]]:
    """A copy of the tested mapping for inspection or documentation."""
    return dict(_DECISION_TABLE)

