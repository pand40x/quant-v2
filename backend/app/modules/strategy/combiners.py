"""Combiner policies. Production uses missing_as_zero — the heart of the system.

missing_as_zero: combined = Σ(score_i · w_i) / Σ(w_i over ALL scoring algos).
A missing (None) algo contributes 0 to the numerator but its weight STAYS in the
denominator. So a stock supported by only 1-2 factors cannot inflate to the top;
multi-factor-confirmed names rise. Do not "renormalize" the denominator.
"""
from __future__ import annotations

import math


def combine_missing_as_zero(scores: dict[str, float], weights: dict[str, float]) -> float | None:
    """scores: {algo_id: 0-100} only for algos that produced a score.
    weights: {algo_id: weight} for ALL scoring algos (denominator)."""
    denom = sum(weights.values())
    if denom == 0:
        return None
    numer = 0.0
    for algo_id, weight in weights.items():
        value = scores.get(algo_id, 0.0)
        numer += (value if math.isfinite(value) else 0.0) * weight
    return numer / denom
