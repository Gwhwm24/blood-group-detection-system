from __future__ import annotations

import pytest

from src.classifier import classify_reactions, decision_table


@pytest.mark.parametrize(
    ("anti_a", "anti_b", "anti_d", "expected"),
    [
        ("negative", "negative", "negative", "O-"),
        ("positive", "negative", "negative", "A-"),
        ("negative", "positive", "negative", "B-"),
        ("positive", "positive", "negative", "AB-"),
        ("negative", "negative", "positive", "O+"),
        ("positive", "negative", "positive", "A+"),
        ("negative", "positive", "positive", "B+"),
        ("positive", "positive", "positive", "AB+"),
    ],
)
def test_all_eight_abo_rh_combinations(anti_a: str, anti_b: str, anti_d: str, expected: str) -> None:
    result = classify_reactions(
        {"anti_a": anti_a, "anti_b": anti_b, "anti_d": anti_d},
        confidence=0.95,
        quality_status="pass",
    )
    assert result.blood_group == expected
    assert result.decision_status == "accepted"


def test_invalid_or_malformed_observation_never_creates_group() -> None:
    invalid = classify_reactions(
        {"anti_a": "positive", "anti_b": "invalid", "anti_d": "negative"},
        confidence=0.9,
        quality_status="pass",
    )
    malformed = classify_reactions(
        {"anti_a": "positive", "anti_b": "unexpected", "anti_d": "negative"},
        confidence=0.9,
        quality_status="pass",
    )
    assert invalid.blood_group is None
    assert malformed.blood_group is None
    assert invalid.decision_status == malformed.decision_status == "invalid"


def test_table_is_complete_and_unique() -> None:
    mapping = decision_table()
    assert len(mapping) == 8
    assert len({result[2] for result in mapping.values()}) == 8

