"""Momentum 12-1 (Jegadeesh-Titman). 12-month return, skip the most recent month.

Per-symbol score is an absolute linear map for transparency; the WEIGHTED pipeline
REPLACES it with the cross-sectional percentile rank across the universe.
"""
from __future__ import annotations

import numpy as np

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import monthly_resample


class Momentum12_1(Algorithm):
    id = "momentum_12_1"
    score_key = "momentum"
    version = "1"

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        monthly = monthly_resample(ctx.prices["adj_close"])
        if len(monthly) < 14:
            return self._none()
        m = monthly.iloc[-2]
        m12 = monthly.iloc[-14]
        if m12 == 0:
            return self._none()
        mom = (m - m12) / m12
        score = float(np.clip(50 + mom * 100, 0, 100))
        return AlgorithmResult(score=score, features={"mom_12_1": float(mom)}, version=self.version)
