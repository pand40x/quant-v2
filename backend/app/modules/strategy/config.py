from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class StrategyConfig:
    id: str
    scoring_algos: list[str]  # algorithm ids that feed combined_score
    weights: dict[str, float]  # by algorithm id
    combiner_policy: str = "missing_as_zero"
    bank_quality_veto: bool = False
    bear_regime_cap: float | None = 49.99

    # Observability algos that still run each pass (for Signal.scores / UI).
    observability_algos: list[str] = field(default_factory=list)
