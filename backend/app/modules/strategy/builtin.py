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
    # Faz 6c (2026-07-06): robust_shrunk_0.5 ADOPTED — the first candidate in
    # the project's history to clear the OOS+DSR double gate, evaluated on the
    # CLEAN engine (t+1 fills everywhere, raw-feature ranks, real skip-month,
    # honest MaxDD). Evidence chain:
    #   1. Calibration (t+1 labels): OOS Sharpe 2.67 vs default 2.54
    #      (margin >= 0.10), DSR 0.98 deflated by 4153 trials (PSR 1.00).
    #   2. Full standard-backtest A/B (weight_ab_runs, 2023-07 -> 2026-07):
    #      CAGR 59.8% -> 76.1%, Sharpe 1.46 -> 1.81, MaxDD -26.5% -> -18.3%,
    #      win rate 63.9% -> 69.4%, alpha 18.7% -> 32.7%, beta 1.11 -> 1.06 —
    #      no metric conceded.
    # Structure vs the prior (Faz 5) default: trend_leaders thinned
    # 0.22 -> ~0.12, sector_rotation 0.175 -> ~0.26 and fifty_two_week
    # 0.175 -> ~0.21 thickened; residual_momentum 0.14 -> ~0.077.
    # Values = the calibration's chosen_weights × 1.03: missing_as_zero
    # divides by Σweights, so a uniform scale changes NO combined score —
    # this only preserves the documented Σ=1.03 bookkeeping and the 50/40/30
    # label range. Prior weights + their rationale live in git history;
    # re-run `weight-ab` (full A/B) before any future change.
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
