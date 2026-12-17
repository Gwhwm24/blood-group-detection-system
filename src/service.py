"""Orchestration shared by the dashboard and integration tests."""

from __future__ import annotations

from dataclasses import dataclass
from statistics import mean

import numpy as np

from src.agglutination import ReactionObservation, analyze_reactions
from src.classifier import ClassificationResult, classify_reactions
from src.config import Settings
from src.preprocessing import PreprocessedImage, preprocess_image


@dataclass(frozen=True)
class AnalysisOutcome:
    settings: Settings
    preprocessed: PreprocessedImage
    observations: dict[str, ReactionObservation]
    classification: ClassificationResult


def analyze_image(image: np.ndarray, settings: Settings) -> AnalysisOutcome:
    preprocessed = preprocess_image(image, settings)
    observations = analyze_reactions(preprocessed, settings)
    overall_confidence = mean(item.confidence for item in observations.values())
    classification = classify_reactions(
        {reagent: item.decision for reagent, item in observations.items()},
        confidence=overall_confidence,
        quality_status=preprocessed.quality.status,
        review_confidence_threshold=settings.review_confidence_threshold,
    )
    return AnalysisOutcome(settings, preprocessed, observations, classification)
