"""Volatility Filter — ATR-based stop/target + low-vol anomaly score.

Observability (does not feed combined_score) but drives the high-vol veto and emits
stop_loss / take_profit on every signal.
"""
from __future__ import annotations

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import atr, score_low

STOP_ATR = 2.5
TARGET_ATR = 4.0


class VolFilter(Algorithm):
    id = "vol_filter"
    score_key = "vol_filter"
    version = "1"

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        df = ctx.prices
        if len(df) < 20:
            return self._none()
        c = float(df["close"].iloc[-1])
        a = atr(df)
        if a != a or c == 0:
            return self._none()
        atr_pct = a / c * 100
        stop = c - STOP_ATR * a
        target = c + TARGET_ATR * a
        # Low-vol anomaly: calmer names score higher.
        score = score_low(atr_pct, 0.8, 6.0)
        feats = {"atr_pct": float(atr_pct), "stop_loss": float(stop), "take_profit": float(target)}
        return AlgorithmResult(score=float(score), features=feats, version=self.version)
