"""Dilution Flag — recent rights issue (bedelli) = share dilution (negative). Event-dated
→ PIT-safe. Observability: high score = clean (no recent dilution), low = recently diluted."""
from __future__ import annotations

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import score_high, score_low

CLEAN = 100.0
WINDOW_M = 24.0


class DilutionFlag(Algorithm):
    id = "dilution_flag"
    score_key = "dilution_flag"
    version = "1"

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        d = ctx.dilution
        if not d or d.get("months_since_rights") is None:
            # The source stores events, not a per-symbol "checked clean" row.
            # Absence therefore cannot distinguish no event from no coverage.
            return self._none()
        months = d["months_since_rights"]
        if months > WINDOW_M:
            return AlgorithmResult(score=CLEAN, features={"months_since_rights": float(months)}, version=self.version)
        ratio = d.get("rights_ratio") or 0.0
        recency = score_low(months, 0.0, WINDOW_M)  # more recent → bigger penalty
        size = score_high(ratio, 0.0, 50.0)  # bigger rights ratio → bigger penalty
        penalty = recency * 0.6 + size * 0.4
        score = max(0.0, CLEAN - penalty)
        return AlgorithmResult(
            score=float(score),
            features={"months_since_rights": float(months), "rights_ratio": float(ratio)},
            version=self.version,
        )
