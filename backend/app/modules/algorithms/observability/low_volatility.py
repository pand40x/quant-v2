"""Low-volatility factor / betting-against-beta long leg (Frazzini-Pedersen 2014;
Blitz-van Vliet 2007): lower realized volatility earns higher risk-adjusted returns,
and it diversifies a momentum core. 120-day realized vol of daily returns, inverted.
Price-only, all sectors. Observability; tested for scoring adoption (briefing H5).
"""
from __future__ import annotations

import numpy as np

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import score_low


class LowVolatility(Algorithm):
    id = "low_volatility"
    score_key = "low_volatility"
    version = "1"

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        close = ctx.prices["adj_close"]
        if len(close) < 130:
            return self._none()
        rets = close.pct_change().dropna().to_numpy()[-120:]
        if len(rets) < 60:
            return self._none()
        vol = float(np.std(rets, ddof=1))
        if not (vol > 0):
            return self._none()
        return AlgorithmResult(
            score=score_low(vol, 0.01, 0.05),  # daily realized vol; lower → higher score
            features={"realized_vol_120d": vol},
            version=self.version,
        )
