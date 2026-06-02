"""Short Momentum 3-1 — 3-month return, skip the most recent month."""
from __future__ import annotations

import numpy as np

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import monthly_resample


class ShortMomentum3_1(Algorithm):
    id = "short_momentum_3_1"
    score_key = "mom_3_1"
    version = "1"

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        monthly = monthly_resample(ctx.prices["adj_close"])
        if len(monthly) < 5:
            return self._none()
        m = monthly.iloc[-2]
        m3 = monthly.iloc[-5]
        if m3 == 0:
            return self._none()
        mom = (m - m3) / m3
        score = float(np.clip(50 + mom * 200, 0, 100))
        return AlgorithmResult(score=score, features={"mom_3_1": float(mom)}, version=self.version)
