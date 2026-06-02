"""Regime Filter — market context (not a per-symbol score).

Classifies the market into BULL/BEAR/PANIC/UNKNOWN from the index (+ optional FX).
The combine layer reads this to apply veto caps.
"""
from __future__ import annotations

import pandas as pd

from app.domain.enums import Regime
from app.modules.algorithms.indicators import atr


def classify_regime(benchmark: pd.DataFrame | None, fx: pd.DataFrame | None = None) -> Regime:
    if benchmark is None or len(benchmark) < 200:
        return Regime.UNKNOWN

    close = benchmark["close"]
    atr60 = atr(benchmark.tail(80), period=60)
    atr_ratio = atr60 / close.iloc[-1] if close.iloc[-1] else 0.0

    fx_vol = 0.0
    if fx is not None and len(fx) >= 21:
        fx_vol = float(fx["close"].pct_change().tail(20).std())

    if (atr_ratio == atr_ratio and atr_ratio > 0.04) or fx_vol > 0.025:
        return Regime.PANIC

    ma200 = close.rolling(200).mean().iloc[-1]
    if close.iloc[-1] > ma200:
        return Regime.BULL
    return Regime.BEAR
