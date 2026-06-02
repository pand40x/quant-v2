"""Score -> label mapping. Thresholds are calibrated to the missing_as_zero
combiner output range; do not change arbitrarily (see docs)."""
from __future__ import annotations

from app.core.config import settings
from app.domain.enums import Label


def score_to_label(score: float | None) -> Label:
    if score is None:
        return Label.AVOID
    if score >= settings.label_strong_buy:
        return Label.STRONG_BUY
    if score >= settings.label_buy:
        return Label.BUY
    if score >= settings.label_hold:
        return Label.HOLD
    return Label.AVOID
