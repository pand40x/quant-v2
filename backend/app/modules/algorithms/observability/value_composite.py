"""Value composite — Earnings Yield (E/P) + Book-to-Price (B/P), point-in-time.

BIST's strongest, most-robust factor is value (Gokcen 2023), and it is ~-0.5/-0.6
correlated with the engine's momentum core → crash-dampening. The 8 scored factors
are all momentum/trend, so there is NO value in the combined score; this adds it.

E/P = net_income / market_cap, B/P = (total_assets - total_liabilities) / market_cap,
market_cap = shares * close (PIT: fundamentals are release_date<=t). Banks/insurance
excluded (no comparable book/earnings). This algo emits raw E/P and B/P as features;
the pipeline replaces the score with the cross-sectional avg-rank of E/P and B/P
(like momentum_12_1) — absolute value thresholds are unreliable in TRY-nominal, so a
cross-sectional measure gives the factor a fair test. The score below is only a
fallback for single-symbol contexts where no cross-section exists.
"""
from __future__ import annotations

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import score_high

EXCLUDED = {"Banka", "Sigorta"}


class ValueComposite(Algorithm):
    id = "value_composite"
    score_key = "value_composite"
    version = "1"

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        if ctx.sector in EXCLUDED or not ctx.fundamentals:
            return self._none()
        cur = ctx.fundamentals.get("cur")
        if not cur:
            return self._none()
        shares = cur.get("shares")
        price = float(ctx.prices["close"].iloc[-1]) if len(ctx.prices) else None
        if not shares or not price:
            return self._none()
        market_cap = price * shares
        if market_cap <= 0:
            return self._none()

        ni = cur.get("net_income")
        ta = cur.get("total_assets")
        tl = cur.get("total_liabilities")
        ep = (ni / market_cap) if ni is not None else None
        equity = (ta - tl) if (ta is not None and tl is not None) else None
        bp = (equity / market_cap) if equity is not None else None
        if ep is None and bp is None:
            return self._none()

        feats: dict[str, float] = {}
        if ep is not None:
            feats["val_ep"] = float(ep)
        if bp is not None:
            feats["val_bp"] = float(bp)
        # Absolute fallback (overwritten by the pipeline's cross-sectional avg-rank).
        parts = []
        if ep is not None:
            parts.append(score_high(ep, 0.0, 0.50))   # 0–50% earnings yield
        if bp is not None:
            parts.append(score_high(bp, 0.2, 3.0))     # below→above book
        score = sum(parts) / len(parts) if parts else None
        if score is None:
            return self._none()
        return AlgorithmResult(score=float(score), features=feats, version=self.version)
