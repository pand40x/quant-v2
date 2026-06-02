"""Pure domain value objects. No I/O, no DB, no network — unit-testable in isolation."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class AlgorithmResult:
    """One algorithm's verdict on one symbol.

    `score is None` means "this pattern is absent / gate not passed" — it is NOT
    a low score. Features always populate (even when score is None) for
    explainability.
    """

    score: float | None
    features: dict[str, float] = field(default_factory=dict)
    version: str = "1"


@dataclass(slots=True)
class ScoredSymbol:
    """Accumulator the pipeline fills per symbol before persisting a Signal."""

    symbol: str
    sector: str | None = None
    scores: dict[str, float] = field(default_factory=dict)  # per-algo 0-100
    features: dict[str, float] = field(default_factory=dict)
    combined_score: float | None = None
    label: str | None = None
    veto_reasons: list[str] = field(default_factory=list)
    regime: str | None = None
    last_price: float | None = None
    return_1d: float | None = None
    return_5d: float | None = None
    return_1m: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    suggested_position_pct: float | None = None
    health: dict | None = None
