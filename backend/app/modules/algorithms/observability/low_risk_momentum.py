"""Low-Risk Momentum — volatility-adjusted momentum + trend smoothness (R²) +
shallow drawdown. Price-only. Observability."""
from __future__ import annotations

import numpy as np

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import (
    max_drawdown,
    pct_return,
    r2_log_price,
    score_high,
    score_low,
)

WIN = 120


class LowRiskMomentum(Algorithm):
    id = "low_risk_momentum"
    score_key = "low_risk_momentum"
    version = "1"

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        close = ctx.prices["adj_close"]
        if len(close) < WIN + 20:
            return self._none()
        mom = pct_return(close, WIN)
        daily = close.pct_change().tail(WIN)
        vol = float(daily.std()) * np.sqrt(WIN) if daily.std() > 0 else None
        if vol is None:
            return self._none()
        risk_adj = mom / vol
        r2 = r2_log_price(close, WIN)
        dd = abs(max_drawdown(close.tail(WIN)))
        score = (
            score_high(risk_adj, 0.0, 3.0) * 0.5
            + score_high(r2, 0.3, 0.9) * 0.25
            + score_low(dd, 0.10, 0.45) * 0.25
        )
        return AlgorithmResult(
            score=float(score),
            features={"risk_adj_mom": float(risk_adj), "trend_r2": float(r2), "drawdown_120d": float(-dd)},
            version=self.version,
        )
