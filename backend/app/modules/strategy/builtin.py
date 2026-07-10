"""The single production strategy. Weights are a starting configuration derived from
the prior build's backtests — validate with your own backtest before trusting them.
"""
from __future__ import annotations

from app.modules.strategy.config import StrategyConfig

MOMENTUM_BREAKOUT = StrategyConfig(
    id="momentum_breakout",
    scoring_algos=[
        "momentum_12_1",
        "trend_leaders",
        "fifty_two_week",
        "sector_rotation_short",
        "relative_breakout_vs_index",
        "residual_momentum",
    ],
    # Provisional inherited weights. Their 2026-07-06 evidence was produced by
    # the pre-audit methodology and is intentionally hidden by
    # METHODOLOGY_VERSION. Do not describe them as revalidated or change them
    # from a new search until official listing coverage AND historical sector
    # classification make `performance_evidence_valid=true`, then run
    # calibrate -> backtest -> weight-ab. Uniform scaling is immaterial because
    # missing_as_zero divides by Σweights; Σ=1.03 is bookkeeping only.
    weights={
        "momentum_12_1": 0.3305,
        "trend_leaders": 0.1226,
        "fifty_two_week": 0.2073,
        "sector_rotation_short": 0.2646,
        "relative_breakout_vs_index": 0.0281,
        "residual_momentum": 0.0769,
    },
    combiner_policy="missing_as_zero",
    # Bank quality veto needs point-in-time bank ratios; we only have a current
    # snapshot, so it is OFF for the look-ahead-safe backtest (documented).
    bank_quality_veto=False,
    bear_regime_cap=49.99,
    observability_algos=[
        # De-scored in Faz 5 (negative-IC / noise) — still computed for the UI/diagnostics.
        "momentum_acceleration",
        "mean_reversion_rsi",
        "short_momentum_3_1",
        "vol_filter",
        "low_risk_momentum",
        "piotroski_fscore",
        "analyst_consensus",
        "quality_value_momentum",
        "value_composite",
        "gross_profitability",
        "low_volatility",
        "foreign_flow",
        "dilution_flag",
        "bank_quality",
        "health_score",
    ],
)

REGISTRY = {MOMENTUM_BREAKOUT.id: MOMENTUM_BREAKOUT}
