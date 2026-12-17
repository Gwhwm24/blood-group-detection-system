"""Quality checks, fixed-template ROI extraction, and image preprocessing."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import hashlib
from typing import Mapping

import cv2
import numpy as np

from src.config import Settings


@dataclass(frozen=True)
class QualityResult:
    status: str
    messages: tuple[str, ...]
    brightness: float
    focus_variance: float


@dataclass(frozen=True)
class PreprocessedImage:
    """In-memory processing package. The original input remains unchanged."""

    original: np.ndarray
    normalized: np.ndarray
    annotated: np.ndarray
    rois: Mapping[str, np.ndarray]
    roi_bounds: Mapping[str, tuple[int, int, int, int]]
    quality: QualityResult
    roi_template_version: str


def load_image_from_bytes(payload: bytes) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(payload, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("The uploaded file is not a readable image.")
    return image


def validate_image(image: np.ndarray | None, settings: Settings) -> QualityResult:
    """Apply conservative, transparent frame-level quality gates."""
    if image is None or not isinstance(image, np.ndarray) or image.size == 0:
        return QualityResult("fail", ("No readable image was supplied.",), 0.0, 0.0)
    if image.ndim not in (2, 3):
        return QualityResult("fail", ("Image must contain grayscale or color pixels.",), 0.0, 0.0)

    height, width = image.shape[:2]
    gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    brightness = float(np.mean(gray))
    focus_variance = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    failures: list[str] = []
    warnings: list[str] = []

    if width < settings.min_image_width or height < settings.min_image_height:
        failures.append(
            f"Frame is too small ({width}x{height}); minimum is "
            f"{settings.min_image_width}x{settings.min_image_height}."
        )
    if brightness < settings.min_brightness:
        failures.append("Frame is too dark. Check the diffuse lighting and exposure.")
    if brightness > settings.max_brightness:
        failures.append("Frame is too bright or saturated. Reduce reflections or exposure.")
    if focus_variance < settings.min_focus_variance:
        failures.append("Frame is too blurred for reliable texture measurements.")
    elif focus_variance < settings.warning_focus_variance:
        warnings.append("Frame focus is marginal; repeat the capture if possible.")

    if failures:
        return QualityResult("fail", tuple(failures + warnings), brightness, focus_variance)
    if warnings:
        return QualityResult("warning", tuple(warnings), brightness, focus_variance)
    return QualityResult("pass", (), brightness, focus_variance)


def _roi_bounds(
    image_shape: tuple[int, ...],
    template: Mapping[str, tuple[float, float, float, float]],
) -> dict[str, tuple[int, int, int, int]]:
    height, width = image_shape[:2]
    bounds: dict[str, tuple[int, int, int, int]] = {}
    for reagent, (x, y, w, h) in template.items():
        if not (0 <= x < 1 and 0 <= y < 1 and 0 < w <= 1 and 0 < h <= 1):
            raise ValueError(f"{reagent} ROI coordinates must be normalized values inside the image.")
        if x + w > 1 or y + h > 1:
            raise ValueError(f"{reagent} ROI extends outside the image; correct manual calibration.")
        left = max(0, min(width - 1, round(x * width)))
        top = max(0, min(height - 1, round(y * height)))
        right = max(left + 1, min(width, round((x + w) * width)))
        bottom = max(top + 1, min(height, round((y + h) * height)))
        bounds[reagent] = (left, top, right, bottom)
    return bounds


def _normalize_grayscale(gray: np.ndarray) -> np.ndarray:
    """Correct broad illumination gradients while retaining fine clump texture."""
    background = cv2.GaussianBlur(gray, (0, 0), sigmaX=31, sigmaY=31)
    background = np.maximum(background, 1)
    corrected = cv2.divide(gray, background, scale=128)
    corrected = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(corrected)
    return cv2.fastNlMeansDenoising(corrected, None, h=4, templateWindowSize=7, searchWindowSize=21)


def preprocess_image(image: np.ndarray, settings: Settings) -> PreprocessedImage:
    """Create ROI crops using the configured fixed card layout."""
    quality = validate_image(image, settings)
    original = image.copy()
    color = original if original.ndim == 3 else cv2.cvtColor(original, cv2.COLOR_GRAY2BGR)
    gray = cv2.cvtColor(color, cv2.COLOR_BGR2GRAY)
    normalized = _normalize_grayscale(gray)
    bounds = _roi_bounds(color.shape, settings.roi_template)
    rois: dict[str, np.ndarray] = {}
    annotated = color.copy()

    for reagent, (left, top, right, bottom) in bounds.items():
        roi = normalized[top:bottom, left:right].copy()
        if roi.shape[0] < 24 or roi.shape[1] < 24:
            raise ValueError(f"{reagent} ROI is too small; verify the ROI template.")
        rois[reagent] = roi
        cv2.rectangle(annotated, (left, top), (right, bottom), (0, 180, 0), 2)
        cv2.putText(
            annotated,
            reagent.replace("_", "-").upper(),
            (left + 4, max(20, top - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 180, 0),
            2,
            cv2.LINE_AA,
        )

    return PreprocessedImage(
        original=original,
        normalized=normalized,
        annotated=annotated,
        rois=rois,
        roi_bounds=bounds,
        quality=quality,
        roi_template_version=settings.roi_template_version,
    )


def write_image(path: Path, image: np.ndarray) -> Path:
    """Write a derived or original image without changing its caller's array."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), image):
        raise OSError(f"Could not write image to {path}")
    return path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

