"""Foreign Flow — change in foreign-ownership ratio (smart-money flow). BIST-specific,
not in yfinance. Observability/live-only (current value; PIT series accrues from daily
snapshots). Does NOT feed combined_score."""
from __future__ import annotations

import math

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import score_high


class ForeignFlow(Algorithm):
    id = "foreign_flow"
    score_key = "foreign_flow"
    version = "1"

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        f = ctx.foreign
        if not f:
            return self._none()
        c1m, c1w = f.get("chg_1m"), f.get("chg_1w")
        if c1m is None and c1w is None:
            return self._none()
        parts = []
        if c1m is not None and math.isfinite(float(c1m)):
            parts.append(score_high(c1m, -0.5, 0.5))  # monthly Δ in foreign ratio (pp)
        if c1w is not None and math.isfinite(float(c1w)):
            parts.append(score_high(c1w, -0.3, 0.3))
        if not parts:
            return self._none()
        score = sum(parts) / len(parts)
        feats: dict[str, float] = {}
        ratio = f.get("foreign_ratio")
        if ratio is not None and math.isfinite(float(ratio)):
            feats["foreign_ratio"] = float(ratio)
        if c1m is not None and math.isfinite(float(c1m)):
            feats["foreign_chg_1m"] = float(c1m)
        if c1w is not None and math.isfinite(float(c1w)):
            feats["foreign_chg_1w"] = float(c1w)
        return AlgorithmResult(
            score=float(score),
            features=feats,
            version=self.version,
        )
