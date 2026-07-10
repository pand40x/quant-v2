"""Mean Reversion (RSI) — oversold bounce. Small rally-catch sleeve weight."""
from __future__ import annotations

import numpy as np

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import rsi


class MeanReversionRSI(Algorithm):
    id = "mean_reversion_rsi"
    score_key = "mean_rev"
    version = "1"

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        close = ctx.prices["adj_close"]
        if len(close) < 141:
            return self._none()
        r = rsi(close, 14)
        if r != r:  # NaN
            return self._none()
        ret20 = close.pct_change(20)
        # Compare today's observation with the PRIOR distribution. Including
        # the value being scored in its own mean/std mechanically shrinks |z|.
        dist = ret20.iloc[:-1].tail(120).dropna()
        if len(dist) < 30 or dist.std() == 0:
            return self._none({"rsi": float(r)})
        z = (ret20.iloc[-1] - dist.mean()) / dist.std()
        score = 100.0 - r
        if z < -1.5:
            score += 10
        elif z > 1.5:
            score -= 10
        score = float(np.clip(score, 0, 100))
        return AlgorithmResult(
            score=score, features={"rsi": float(r), "ret20d_z": float(z)}, version=self.version
        )
