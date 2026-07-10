"""Piotroski F-Score (9-criterion balance-sheet quality). Industrials only —
banks/insurance excluded. Observability: does NOT feed combined_score."""
from __future__ import annotations

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext

EXCLUDED = {"Banka", "Sigorta"}


def _safe(n, d):
    if n is None or d in (None, 0):
        return None
    return n / d


class PiotroskiFScore(Algorithm):
    id = "piotroski_fscore"
    score_key = "piotroski_fscore"
    version = "1"

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        if ctx.sector in EXCLUDED or not ctx.fundamentals:
            return self._none()
        cur = ctx.fundamentals.get("cur")
        prev = ctx.fundamentals.get("prev")
        if not cur or not prev:
            return self._none()

        roa = _safe(cur.get("net_income"), cur.get("total_assets"))
        roa_p = _safe(prev.get("net_income"), prev.get("total_assets"))
        ocf = cur.get("operating_cash_flow")
        cr = _safe(cur.get("current_assets"), cur.get("current_liabilities"))
        cr_p = _safe(prev.get("current_assets"), prev.get("current_liabilities"))
        lev = _safe(cur.get("long_term_debt"), cur.get("total_assets"))
        lev_p = _safe(prev.get("long_term_debt"), prev.get("total_assets"))
        gm = _safe(cur.get("gross_profit"), cur.get("total_revenue"))
        gm_p = _safe(prev.get("gross_profit"), prev.get("total_revenue"))
        at = _safe(cur.get("total_revenue"), cur.get("total_assets"))
        at_p = _safe(prev.get("total_revenue"), prev.get("total_assets"))

        checks: list[bool | None] = [
            (roa > 0) if roa is not None else None,                      # 1 profitability
            (ocf > 0) if ocf is not None else None,                      # 2 cash flow
            (roa > roa_p) if (roa is not None and roa_p is not None) else None,  # 3 ΔROA
            (ocf > cur.get("net_income")) if (ocf is not None and cur.get("net_income") is not None) else None,  # 4 accruals
            (lev < lev_p) if (lev is not None and lev_p is not None) else None,  # 5 Δleverage
            (cr > cr_p) if (cr is not None and cr_p is not None) else None,      # 6 Δcurrent ratio
            (cur.get("shares") <= prev.get("shares")) if (cur.get("shares") and prev.get("shares")) else None,  # 7 no dilution
            (gm > gm_p) if (gm is not None and gm_p is not None) else None,      # 8 Δgross margin
            (at > at_p) if (at is not None and at_p is not None) else None,      # 9 Δasset turnover
        ]
        evaluated = [c for c in checks if c is not None]
        # The published F-score is the sum of nine binary signals. Renormalizing
        # a partial 6/6 observation to 100 makes it indistinguishable from 9/9
        # and systematically rewards missing statements, so fail closed.
        if len(evaluated) != 9:
            return self._none({"fscore_evaluated": float(len(evaluated))})
        points = sum(1 for c in evaluated if c)
        score = points * 100.0 / 9.0
        return AlgorithmResult(
            score=float(score),
            features={"fscore_points": float(points), "fscore_evaluated": float(len(evaluated)),
                      "roa": float(roa) if roa is not None else float("nan")},
            version=self.version,
        )
