"""Analyst Consensus — target-price upside × recommendation tilt. Observability."""
from __future__ import annotations

import math

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import score_high

REC_TILT = {
    "strong_buy": 1.0, "buy": 0.78, "outperform": 0.78,
    "hold": 0.5, "neutral": 0.5, "none": 0.5, "": 0.5,
    "underperform": 0.25, "sell": 0.22, "strong_sell": 0.0,
}


class AnalystConsensus(Algorithm):
    id = "analyst_consensus"
    score_key = "analyst_consensus"
    version = "1"

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        a = ctx.analyst
        # Accept yfinance (has n_analysts) OR İş Yatırım (target + rec, no n_analysts).
        if not a or not a.get("target_mean"):
            return self._none()
        price = float(ctx.prices["close"].iloc[-1]) if len(ctx.prices) else None
        target = a.get("target_mean")
        if (
            not price
            or not target
            or not math.isfinite(float(price))
            or not math.isfinite(float(target))
            or float(target) <= 0
        ):
            return self._none()
        upside = target / price - 1.0
        tilt = REC_TILT.get((a.get("rec_key") or "none").lower(), 0.5)
        score = score_high(upside, -0.10, 0.50) * 0.6 + tilt * 100.0 * 0.4
        feats = {"target_upside": float(upside)}
        if a.get("n_analysts"):
            feats["n_analysts"] = float(a["n_analysts"])
        return AlgorithmResult(score=float(score), features=feats, version=self.version)
