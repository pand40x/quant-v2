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
        "momentum_acceleration",
        "mean_reversion_rsi",
        "short_momentum_3_1",
        "relative_breakout_vs_index",
        "residual_momentum",
    ],
    weights={
        "momentum_12_1": 0.305,
        "trend_leaders": 0.22,
        "fifty_two_week": 0.175,
        "sector_rotation_short": 0.175,
        "momentum_acceleration": 0.07,
        "mean_reversion_rsi": 0.02,
        "short_momentum_3_1": 0.02,
        "relative_breakout_vs_index": 0.015,
        # Faz 4 / briefing H6: market-orthogonalized momentum (Blitz-Huij-Martens).
        # Adopted at a modest weight — the validated seed config that beat default OOS
        # across all 3 time blocks (DSR-deflated). combiner normalizes by Σweights (1.03).
        "residual_momentum": 0.03,
    },
    combiner_policy="missing_as_zero",
    # Bank quality veto needs point-in-time bank ratios; we only have a current
    # snapshot, so it is OFF for the look-ahead-safe backtest (documented).
    bank_quality_veto=False,
    bear_regime_cap=49.99,
    observability_algos=[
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
