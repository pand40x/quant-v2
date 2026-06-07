"""Composite position-health as a selection factor — the 6-component health engine
(rel-strength / momentum-20d / signed-trend-R² / drawdown-resilience / volume / low-vol).
Hypothesis (user): the quality/stability tilt — especially drawdown-resilience +
trend-quality + low-vol — aids downside protection and trims max-drawdown on BIST's
bad days. Pure + look-ahead-safe (delegates to modules/health). Observability; under
test for scoring adoption (OOS+DSR gate).
"""
from __future__ import annotations

from app.core.config import settings
from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.health.engine import compute_health


class HealthScore(Algorithm):
    id = "health_score"
    score_key = "health_score"
    version = "1"
    requires = frozenset({"benchmark"})

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        h = compute_health(
            ctx.prices, ctx.benchmark, green=settings.health_green, red=settings.health_red
        )
        if h is None or h.get("score") is None:
            return self._none(h.get("components") if h else None)
        return AlgorithmResult(
            score=float(h["score"]),
            features=h.get("components") or {},
            version=self.version,
        )
