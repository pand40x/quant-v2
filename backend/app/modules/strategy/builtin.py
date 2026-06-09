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
    weights={
        "momentum_12_1": 0.305,
        "trend_leaders": 0.22,
        "fifty_two_week": 0.175,
        "sector_rotation_short": 0.175,
        "relative_breakout_vs_index": 0.015,
        # Faz 5 (engine-upgrade): residual_momentum (market-orthogonalized momentum,
        # Blitz-Huij-Martens) re-weighted 0.03 → 0.14. The 0.11 came ENTIRELY from
        # de-scoring three weak factors: momentum_acceleration (IC -0.044, t=-2.09,
        # significant NEGATIVE), mean_reversion_rsi (IC +0.003, t=0.17, noise) and
        # short_momentum_3_1 (IC -0.001, noise). Σweights stays 1.03 so the
        # missing_as_zero denominator and the 50/40/30 label calibration are preserved.
        # OOS-validated (test Sharpe +0.26, DSR 0.999 deflated by 1500 trials, robust
        # across residual∈[0.07,0.20] and cost stress to 50bps). drop_proportional (no
        # residual boost) was ~flat → the edge is the residual boost, not the pruning.
        # On the full 45m window: PF 2.34→2.50, Sharpe 1.90→1.96, Sortino 2.28→2.36,
        # Calmar 3.45→4.33, maxDD -27.9%→-24.7%, CAGR +10.6pp. sector_rotation_short
        # is KEPT (dropping it fails OOS hard: it is load-bearing in the combiner).
        "residual_momentum": 0.14,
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
