"""Advanced position-health engine.

Answers "is this held position deteriorating?" with a 0-100 composite. Improves
on the legacy 3-equal-mean health (rel-strength / momentum / volume) by adding
three structure components and weighting them:

  rel_strength_60d    0.24  leadership vs XU100 (60d)
  momentum_20d        0.18  recent direction (20d return)
  trend_quality       0.20  R² of the log-price trend — smooth > choppy
  drawdown_resilience 0.16  proximity to the 120d high — shallow dip > deep
  volume_ratio        0.10  participation (5d vs 60d avg volume)
  low_volatility      0.12  calm uptrend > violent one (120d realized vol)

Pure + look-ahead-safe: consumes only prices/volume/benchmark already sliced to
`at` by the context builder. Missing components renormalize over what's present
(a held name with a data gap still gets a price-based reading); < 3 available →
unknown. Component keys stay backward-compatible with the legacy 3.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.modules.algorithms.indicators import pct_return, relative_strength, score_high, score_low

HEALTH_WEIGHTS: dict[str, float] = {
    "rel_strength_60d": 0.24,
    "momentum_20d": 0.18,
    "trend_quality": 0.20,
    "drawdown_resilience": 0.16,
    "volume_ratio": 0.10,
    "low_volatility": 0.12,
}


def _signed_trend_r2(close: pd.Series, n: int = 90) -> float | None:
    """Signed R² of an OLS line through log-price (last n bars): magnitude =
    trend smoothness, sign = slope direction. A smooth *uptrend* → +R² (healthy);
    a smooth *downtrend* → −R² (unhealthy); choppy → ~0. Range [-1, 1]."""
    s = close.dropna().tail(n)
    if len(s) < 30:
        return None
    y = np.log(s.to_numpy(dtype=float))
    x = np.arange(len(y), dtype=float)
    xm, ym = x.mean(), y.mean()
    sxx = float(((x - xm) ** 2).sum())
    syy = float(((y - ym) ** 2).sum())
    sxy = float(((x - xm) * (y - ym)).sum())
    if sxx <= 0 or syy <= 0:
        return None
    r2 = (sxy * sxy) / (sxx * syy)
    return r2 if sxy >= 0 else -r2


def _drawdown_from_high(close: pd.Series, n: int = 120) -> float | None:
    """Current price vs its trailing-n high, as a ≤0 fraction (0 = at the high)."""
    s = close.dropna().tail(n)
    if len(s) < 20:
        return None
    peak = float(s.max())
    if peak <= 0:
        return None
    return float(s.iloc[-1]) / peak - 1.0


def _realized_vol(close: pd.Series, n: int = 120) -> float | None:
    """Annualized stdev of daily returns over the last n bars."""
    s = close.dropna().tail(n + 1)
    if len(s) < 30:
        return None
    rets = s.pct_change().dropna()
    if rets.empty:
        return None
    return float(rets.std() * np.sqrt(252.0))


def health_label(score: float | None, green: float = 80.0, red: float = 35.0) -> str:
    """🟢 green (≥green) / 🟡 neutral / 🔴 red (<red) / unknown."""
    if score is None or not np.isfinite(score):
        return "unknown"
    if score >= green:
        return "green"
    if score < red:
        return "red"
    return "neutral"


def compute_health(
    prices: pd.DataFrame | None,
    benchmark: pd.DataFrame | None,
    green: float = 70.0,
    red: float = 30.0,
) -> dict | None:
    """Composite position-health snapshot → {score, label, components} or None.

    `prices` needs `adj_close` (+ `volume` for the volume component); `benchmark`
    needs `adj_close`. Both are assumed already sliced to the as-of date.
    """
    if prices is None or getattr(prices, "empty", True) or "adj_close" not in prices.columns:
        return None
    close = prices["adj_close"]
    comps: dict[str, float | None] = {}

    # Relative strength vs benchmark (ratio of 60d returns).
    if benchmark is not None and not benchmark.empty and "adj_close" in benchmark.columns and len(close) >= 61:
        rs = relative_strength(close, benchmark["adj_close"], 60)
        comps["rel_strength_60d"] = (
            score_high(rs, 0.85, 1.5) if np.isfinite(rs) else None
        )
    else:
        comps["rel_strength_60d"] = None

    m20 = pct_return(close, 20) if len(close) >= 21 else None
    comps["momentum_20d"] = (
        score_high(m20 * 100.0, -12.0, 18.0)
        if m20 is not None and np.isfinite(m20)
        else None
    )

    r2 = _signed_trend_r2(close)
    comps["trend_quality"] = score_high(r2, -0.1, 0.85) if r2 is not None else None

    dd = _drawdown_from_high(close)
    comps["drawdown_resilience"] = score_high(dd, -0.45, -0.02) if dd is not None else None

    vol = prices["volume"] if "volume" in prices.columns else None
    if vol is not None and len(vol.dropna()) >= 60:
        v60 = float(vol.tail(60).mean())
        comps["volume_ratio"] = (
            score_high(float(vol.tail(5).mean()) / v60, 0.7, 2.0) if v60 > 0 else None
        )
    else:
        comps["volume_ratio"] = None

    rv = _realized_vol(close)
    comps["low_volatility"] = score_low(rv, 0.25, 0.85) if rv is not None else None

    avail = {k: v for k, v in comps.items() if v is not None and np.isfinite(v)}
    rounded = {
        k: (round(float(v), 1) if v is not None and np.isfinite(v) else None)
        for k, v in comps.items()
    }
    if len(avail) < 3:
        return {"score": None, "label": "unknown", "components": rounded}

    wsum = sum(HEALTH_WEIGHTS[k] for k in avail)
    score = sum(HEALTH_WEIGHTS[k] * v for k, v in avail.items()) / wsum
    return {"score": round(float(score), 1), "label": health_label(score, green, red), "components": rounded}
