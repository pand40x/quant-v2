"""Low-volatility factor / betting-against-beta long leg (Frazzini-Pedersen 2014;
Blitz-van Vliet 2007): lower realized volatility earns higher risk-adjusted returns,
and it diversifies a momentum core. 120-day realized vol of daily returns, inverted.
Price-only, all sectors. Observability; tested for scoring adoption (briefing H5).
"""
from __future__ import annotations

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import score_low
from app.modules.strategy.risk_adjustments import realized_volatility_120d


class LowVolatility(Algorithm):
    id = "low_volatility"
    score_key = "low_volatility"
    version = "1"

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        close = ctx.prices["adj_close"]
        if len(close) < 130:
            return self._none()
        vol = realized_volatility_120d(close)
        if vol is None:
            return self._none()
        return AlgorithmResult(
            score=score_low(vol, 0.01, 0.05),  # daily realized vol; lower → higher score
            features={"realized_vol_120d": vol},
            version=self.version,
        )
