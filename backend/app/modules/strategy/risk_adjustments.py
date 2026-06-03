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


def inverse_vol_weights(vols: list[float | None]) -> list[float]:
    """Inverse-volatility portfolio weights for a basket of picks (sum to 1).

    Missing/invalid vols fall back to the basket median; an all-missing basket falls
    back to equal weight. Lower-vol names get more capital → trims the single-name
    dispersion drag that hurts the equal-weight average in choppy months (validated
    OOS: ~-1.4pp max-drawdown, +1-2 beat months at a small CAGR cost, flat Sharpe).
    """
    n = len(vols)
    if n == 0:
        return []
    arr = np.array([v if (v is not None and v > 0) else np.nan for v in vols], dtype=float)
    if np.all(np.isnan(arr)):
        return [1.0 / n] * n
    arr = np.where(np.isnan(arr), np.nanmedian(arr), arr)
    inv = 1.0 / arr
    return (inv / inv.sum()).tolist()
