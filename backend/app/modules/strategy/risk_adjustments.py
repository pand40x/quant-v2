"""Production score-level risk adjustments shared by signals and backtests."""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.core.config import settings


def apply_atr_score_penalty(score: float, atr_pct: float | None) -> float:
    """Softly demote high-ATR names instead of hard-vetoing them."""
    if atr_pct is None or not np.isfinite(float(atr_pct)):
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
    atr = np.where(np.isfinite(atr_pct), atr_pct, threshold)
    penalty = np.maximum(0.0, atr - threshold) * per_pct
    return np.maximum(0.0, scores - penalty)


def inverse_vol_weights(vols: list[float | None]) -> list[float]:
    """Inverse-volatility portfolio weights for a basket of picks (sum to 1).

    Missing/invalid vols fall back to the basket median; an all-missing basket falls
    back to equal weight. Lower-vol names get more capital. Historical performance
    claims are intentionally omitted until the audited PIT backtest is valid again.
    """
    n = len(vols)
    if n == 0:
        return []
    arr = np.array(
        [
            float(v)
            if v is not None and np.isfinite(float(v)) and float(v) > 0
            else np.nan
            for v in vols
        ],
        dtype=float,
    )
    if np.all(np.isnan(arr)):
        return [1.0 / n] * n
    arr = np.where(np.isnan(arr), np.nanmedian(arr), arr)
    inv = 1.0 / arr
    return (inv / inv.sum()).tolist()


def realized_volatility_120d(close: pd.Series, at: pd.Timestamp | None = None) -> float | None:
    """Daily realized volatility used by both signals and backtest sizing."""
    series = close[close.index <= at] if at is not None else close
    returns = series.dropna().pct_change().dropna().to_numpy(dtype=float)[-120:]
    if len(returns) < 60:
        return None
    value = float(np.std(returns, ddof=1))
    return value if np.isfinite(value) and value > 0 else None
