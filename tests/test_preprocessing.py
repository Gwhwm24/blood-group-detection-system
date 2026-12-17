from __future__ import annotations

import numpy as np

from src.preprocessing import preprocess_image, validate_image
from tests.helpers import synthetic_card


def test_fixed_template_returns_three_independent_rois(settings) -> None:
    source = synthetic_card(settings)
    before = source.copy()
    result = preprocess_image(source, settings)
    assert set(result.rois) == {"anti_a", "anti_b", "anti_d"}
    assert all(roi.shape[0] >= 24 and roi.shape[1] >= 24 for roi in result.rois.values())
    assert result.annotated.shape == source.shape
    assert np.array_equal(source, before), "Preprocessing must not mutate the original capture."
    assert result.quality.status in {"pass", "warning"}


def test_dark_or_flat_frame_fails_quality_gate(settings) -> None:
    unusable = np.zeros((720, 1200, 3), dtype=np.uint8)
    quality = validate_image(unusable, settings)
    assert quality.status == "fail"
    assert any("dark" in message.lower() for message in quality.messages)

