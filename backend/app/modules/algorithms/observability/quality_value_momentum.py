"""Quality-Value-Momentum composite. Quality (ROA) + Value (earnings yield) +
Momentum (6mo) + Liquidity. Needs fundamentals + price. Observability."""
from __future__ import annotations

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
        if not ta or not shares:
            return self._none()

        price = float(ctx.prices["close"].iloc[-1]) if len(ctx.prices) else None
        if not price:
            return self._none()
        roa = (ni / ta) if ni is not None else None
        market_cap = price * shares
        earnings_yield = (ni / market_cap) if (ni is not None and market_cap) else None
        mom = pct_return(ctx.prices["adj_close"], 120)

        quality = score_high(roa, 0.0, 0.20) if roa is not None else 0.0
        value = score_high(earnings_yield, 0.0, 0.20) if earnings_yield is not None else 0.0
        momentum = score_high(mom, 0.0, 0.50) if mom == mom else 0.0
        score = quality * 0.35 + value * 0.35 + momentum * 0.30
        return AlgorithmResult(
            score=float(score),
            features={"roa": float(roa) if roa is not None else float("nan"),
                      "earnings_yield": float(earnings_yield) if earnings_yield is not None else float("nan")},
            version=self.version,
        )
