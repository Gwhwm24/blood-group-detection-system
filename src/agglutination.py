"""Transparent feature-based agglutination scoring."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Mapping

import cv2
import numpy as np

from src.config import Settings
from src.preprocessing import PreprocessedImage


@dataclass(frozen=True)
class ReactionObservation:
    reagent: str
    decision: str
    score: float
    confidence: float
    features: dict[str, float | int]
    message: str = ""


def _entropy(gray: np.ndarray) -> float:
    histogram = cv2.calcHist([gray], [0], None, [256], [0, 256]).ravel()
    probabilities = histogram / max(float(histogram.sum()), 1.0)
    probabilities = probabilities[probabilities > 0]
    return float(-np.sum(probabilities * np.log2(probabilities)))


def extract_features(roi: np.ndarray) -> dict[str, float | int]:
    """Produce reproducible, inspectable signals from one reaction ROI."""
    if roi.ndim == 3:
        roi = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    if roi.size == 0 or min(roi.shape[:2]) < 24:
        raise ValueError("ROI is unavailable or too small.")

    variance = float(np.var(roi))
    std_dev = float(np.std(roi))
    edges = cv2.Canny(roi, 35, 105)
    edge_density = float(np.count_nonzero(edges) / edges.size)
    _, thresholded = cv2.threshold(
        roi, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU
    )
    component_count, _, stats, _ = cv2.connectedComponentsWithStats(thresholded, 8)
    areas = stats[1:, cv2.CC_STAT_AREA] if component_count > 1 else np.array([])
    meaningful = areas[(areas >= 8) & (areas <= roi.size * 0.25)]
    dark_ratio = float(np.count_nonzero(roi < 100) / roi.size)
    return {
        "mean_intensity": float(np.mean(roi)),
        "std_intensity": std_dev,
        "local_variance": variance,
        "edge_density": edge_density,
        "component_count": int(meaningful.size),
        "mean_component_area": float(np.mean(meaningful)) if meaningful.size else 0.0,
        "texture_entropy": _entropy(roi),
        "dark_pixel_ratio": dark_ratio,
    }


def _score(features: Mapping[str, float | int]) -> float:
    """Documented weighted rule; calibration can update thresholds, not hidden code."""
    component_signal = min(float(features["component_count"]) / 25.0, 1.0)
    edge_signal = min(float(features["edge_density"]) / 0.20, 1.0)
    texture_signal = min(float(features["std_intensity"]) / 50.0, 1.0)
    variance_signal = min(float(features["local_variance"]) / 2500.0, 1.0)
    dark_signal = min(float(features["dark_pixel_ratio"]) / 0.35, 1.0)
    return (
        0.25 * component_signal
        + 0.25 * edge_signal
        + 0.25 * texture_signal
        + 0.15 * variance_signal
        + 0.10 * dark_signal
    )


def _confidence(score: float, decision: str, settings: Settings) -> float:
    if decision == "positive":
        margin = (score - settings.positive_threshold) / max(1 - settings.positive_threshold, 0.01)
    elif decision == "negative":
        margin = (settings.negative_threshold - score) / max(settings.negative_threshold, 0.01)
    else:
        gap_midpoint = (settings.positive_threshold + settings.negative_threshold) / 2
        gap_half_width = (settings.positive_threshold - settings.negative_threshold) / 2
        margin = 1 - abs(score - gap_midpoint) / max(gap_half_width, 0.01)
    return max(0.0, min(1.0, float(margin)))


def analyze_roi(reagent: str, roi: np.ndarray, settings: Settings) -> ReactionObservation:
    """Score a single ROI, allowing an explicit unresolved/invalid gap."""
    if settings.negative_threshold >= settings.positive_threshold:
        raise ValueError("Negative threshold must be lower than positive threshold.")
    try:
        features = extract_features(roi)
    except ValueError as error:
        return ReactionObservation(reagent, "invalid", 0.0, 0.0, {}, str(error))

    score = max(0.0, min(1.0, _score(features)))
    if score >= settings.positive_threshold:
        decision = "positive"
        message = "Feature score exceeds the configured positive threshold."
    elif score <= settings.negative_threshold:
        decision = "negative"
        message = "Feature score is below the configured negative threshold."
    else:
        decision = "invalid"
        message = "Feature score falls in the unresolved threshold gap."
    return ReactionObservation(
        reagent=reagent,
        decision=decision,
        score=score,
        confidence=_confidence(score, decision, settings),
        features=features,
        message=message,
    )


def analyze_reactions(
    preprocessed: PreprocessedImage, settings: Settings
) -> dict[str, ReactionObservation]:
    """Analyze all three ROIs and propagate a failed image-quality gate."""
    observations: dict[str, ReactionObservation] = {}
    for reagent in ("anti_a", "anti_b", "anti_d"):
        if preprocessed.quality.status == "fail":
            observations[reagent] = ReactionObservation(
                reagent, "invalid", 0.0, 0.0, {},
                "Image quality failed before reaction analysis.",
            )
        else:
            observations[reagent] = analyze_roi(reagent, preprocessed.rois[reagent], settings)
    return observations

