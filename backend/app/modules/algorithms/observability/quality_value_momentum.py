"""Quality-Value-Momentum composite. Quality (ROA) + Value (earnings yield) +
Momentum (6mo) + Liquidity. Needs fundamentals + price. Observability."""
from __future__ import annotations

import math

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import pct_return, score_high

EXCLUDED = {"Banka", "Sigorta"}


class QualityValueMomentum(Algorithm):
    id = "quality_value_momentum"
    score_key = "quality_value_momentum"
    version = "1"

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        if ctx.sector in EXCLUDED or not ctx.fundamentals:
            return self._none()
        cur = ctx.fundamentals.get("cur")
        if not cur:
            return self._none()
        ni = cur.get("net_income")
        ta = cur.get("total_assets")
        shares = cur.get("shares")
        # The quality + value legs both need net_income; without them the multi-factor
        # pattern is absent → return None (Invariant 1), never a momentum-only partial score.
        # Bounds guards (>0) avoid semantically invalid ratios from bad fundamentals.
        if ni is None or ta is None or ta <= 0 or shares is None or shares <= 0:
            return self._none()

        price = float(ctx.prices["close"].iloc[-1]) if len(ctx.prices) else None
        if not price:
            return self._none()
        market_cap = price * shares
        if market_cap <= 0:
            return self._none()
        roa = ni / ta
        earnings_yield = ni / market_cap
        mom = pct_return(ctx.prices["adj_close"], 120)
        if not math.isfinite(mom):
            return self._none()

        quality = score_high(roa, 0.0, 0.20)
        value = score_high(earnings_yield, 0.0, 0.20)
        momentum = score_high(mom, 0.0, 0.50)
        score = quality * 0.35 + value * 0.35 + momentum * 0.30
        return AlgorithmResult(
            score=float(score),
            features={"roa": float(roa), "earnings_yield": float(earnings_yield)},
            version=self.version,
        )
