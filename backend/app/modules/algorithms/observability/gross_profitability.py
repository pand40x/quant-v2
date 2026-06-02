"""Gross profitability (Novy-Marx, "The Other Side of Value"): gross_profit /
total_assets — a quality measure ~as strong as book-to-market, and accruals-robust.
PIT, banks/insurance excluded. Observability; tested for scoring adoption (briefing H4).
Emits an absolute score for the live diagnostic; the OOS experiment ranks it cross-sectionally.
"""
from __future__ import annotations

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import score_high

EXCLUDED = {"Banka", "Sigorta"}


class GrossProfitability(Algorithm):
    id = "gross_profitability"
    score_key = "gross_profitability"
    version = "1"

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        if ctx.sector in EXCLUDED or not ctx.fundamentals:
            return self._none()
        cur = ctx.fundamentals.get("cur")
        if not cur:
            return self._none()
        gp = cur.get("gross_profit")
        ta = cur.get("total_assets")
        if gp is None or not ta or ta <= 0:
            return self._none()
        gpa = gp / ta
        return AlgorithmResult(
            score=score_high(gpa, 0.0, 0.5),
            features={"gp_to_assets": float(gpa)},
            version=self.version,
        )
