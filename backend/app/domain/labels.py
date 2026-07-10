"""Score -> label mapping. Thresholds are calibrated to the missing_as_zero
combiner output range; do not change arbitrarily (see docs)."""
from __future__ import annotations

from app.domain.enums import Label

STRONG_BUY_THRESHOLD = 50.0
BUY_THRESHOLD = 40.0
HOLD_THRESHOLD = 30.0


def score_to_label(
    score: float | None,
    *,
    strong_buy: float = STRONG_BUY_THRESHOLD,
    buy: float = BUY_THRESHOLD,
    hold: float = HOLD_THRESHOLD,
) -> Label:
    if score is None:
        return Label.AVOID
    if score >= strong_buy:
        return Label.STRONG_BUY
    if score >= buy:
        return Label.BUY
    if score >= hold:
        return Label.HOLD
    return Label.AVOID
