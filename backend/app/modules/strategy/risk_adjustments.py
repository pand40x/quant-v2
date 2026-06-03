"""Production score-level risk adjustments shared by signals and backtests."""
from __future__ import annotations

import numpy as np

from app.core.config import settings


def apply_atr_score_penalty(score: float, atr_pct: float | None) -> float:
    """Softly demote high-ATR names instead of hard-vetoing them."""
    if atr_pct is None:
        return float(score)
    threshold = settings.atr_score_penalty_above
    per_pct = settings.atr_score_penalty_per_pct
    if per_pct <= 0 or atr_pct <= threshold:
        return float(score)
    penalty = (float(atr_pct) - threshold) * per_pct
    return max(0.0, float(score) - penalty)


def apply_atr_score_penalties(scores: np.ndarray, atr_pct: np.ndarray) -> np.ndarray:
    """Vectorized ATR soft-penalty for backtest frame scoring."""
    threshold = settings.atr_score_penalty_above
    per_pct = settings.atr_score_penalty_per_pct
    if per_pct <= 0:
        return scores
    atr = np.where(np.isnan(atr_pct), threshold, atr_pct)
    penalty = np.maximum(0.0, atr - threshold) * per_pct
    return np.maximum(0.0, scores - penalty)
