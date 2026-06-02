"""Foreign Flow — change in foreign-ownership ratio (smart-money flow). BIST-specific,
not in yfinance. Observability/live-only (current value; PIT series accrues from daily
snapshots). Does NOT feed combined_score."""
from __future__ import annotations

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
        if c1m is not None:
            parts.append(score_high(c1m, -0.5, 0.5))  # monthly Δ in foreign ratio (pp)
        if c1w is not None:
            parts.append(score_high(c1w, -0.3, 0.3))
        score = sum(parts) / len(parts)
        return AlgorithmResult(
            score=float(score),
            features={"foreign_ratio": float(f.get("foreign_ratio") or 0.0),
                      "foreign_chg_1m": float(c1m) if c1m is not None else float("nan")},
            version=self.version,
        )
