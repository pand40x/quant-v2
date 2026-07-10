"""Synthetic, DB-free test of the engine: None-gating, determinism, ranking."""
import numpy as np
import pandas as pd

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import SymbolContext
from app.modules.algorithms.scoring.fifty_two_week import FiftyTwoWeek
from app.modules.algorithms.scoring.momentum_12_1 import Momentum12_1
from app.modules.algorithms.scoring.relative_breakout import RelativeBreakoutVsIndex
from app.modules.algorithms.scoring.sector_rotation_short import SectorRotationShort
from app.modules.pipeline import runner
from app.modules.pipeline.runner import run_strategy
from app.modules.strategy.builtin import MOMENTUM_BREAKOUT
from app.modules.strategy.config import StrategyConfig


def _frame(n=500, drift=0.001, seed=0, start=100.0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2022-01-01", periods=n, freq="B")
    rets = rng.normal(drift, 0.01, n)
    close = start * np.cumprod(1 + rets)
    df = pd.DataFrame(
        {"open": close, "high": close * 1.01, "low": close * 0.99,
         "close": close, "adj_close": close, "volume": rng.uniform(1e6, 5e6, n)},
        index=idx,
    )
    return df


def test_none_when_history_too_short():
    df = _frame(n=10)
    ctx = SymbolContext(symbol="X", prices=df, at=df.index[-1])
    assert Momentum12_1().compute(ctx).score is None  # gate: needs 14 month-ends


def test_momentum_scores_when_enough_history():
    df = _frame(n=500, drift=0.002)
    ctx = SymbolContext(symbol="X", prices=df, at=df.index[-1])
    res = Momentum12_1().compute(ctx)
    assert res.score is not None and 0 <= res.score <= 100


def test_runner_is_deterministic_and_ranks():
    bench = _frame(n=500, drift=0.0005, seed=99)
    ctxs = [
        SymbolContext(symbol=s, prices=_frame(drift=d, seed=i), at=bench.index[-1], benchmark=bench)
        for i, (s, d) in enumerate([("AAA", 0.003), ("BBB", 0.0), ("CCC", 0.0015)])
    ]
    out1 = run_strategy(ctxs, MOMENTUM_BREAKOUT)
    out2 = run_strategy(list(reversed(ctxs)), MOMENTUM_BREAKOUT)
    # same ordering regardless of input order (deterministic tie-break)
    assert [s.symbol for s in out1] == [s.symbol for s in out2]
    # combined scores within range
    for s in out1:
        assert s.combined_score is None or 0 <= s.combined_score <= 100


def test_runner_applies_production_atr_soft_penalty(monkeypatch):
    class FixedScoreAlgo:
        def compute(self, ctx):
            # 6.0 ∈ (5.5 penalty threshold, 6.0 high-vol veto] → soft penalty only, no hard veto.
            atr_pct = 6.0 if ctx.symbol == "HIGH_ATR" else 3.5
            return AlgorithmResult(score=80.0, features={"atr_pct": atr_pct})

    monkeypatch.setitem(runner.BY_ID, "fixed_score", FixedScoreAlgo())
    cfg = StrategyConfig(
        id="test",
        scoring_algos=["fixed_score"],
        weights={"fixed_score": 1.0},
        observability_algos=[],
        bear_regime_cap=None,
    )
    bench = _frame(n=500, drift=0.0005, seed=99)
    ctxs = [
        SymbolContext(symbol="LOW_ATR", prices=_frame(seed=1), at=bench.index[-1], benchmark=bench),
        SymbolContext(symbol="HIGH_ATR", prices=_frame(seed=2), at=bench.index[-1], benchmark=bench),
    ]

    by_symbol = {s.symbol: s for s in run_strategy(ctxs, cfg)}

    assert by_symbol["LOW_ATR"].combined_score == 80.0
    assert by_symbol["HIGH_ATR"].combined_score == 77.0  # 80 - (6.0-5.5)*6.0
    assert "atr_score_penalty" in by_symbol["HIGH_ATR"].veto_reasons


def test_runner_treats_nonfinite_algorithm_score_as_missing(monkeypatch):
    class NanAlgo:
        def compute(self, ctx):
            return AlgorithmResult(score=float("nan"), features={})

    monkeypatch.setitem(runner.BY_ID, "nan_algo", NanAlgo())
    cfg = StrategyConfig(
        id="nan-test",
        scoring_algos=["nan_algo"],
        weights={"nan_algo": 1.0},
        observability_algos=[],
        bear_regime_cap=None,
    )
    prices = _frame()
    result = run_strategy(
        [SymbolContext("AAA", prices, prices.index[-1], benchmark=prices)], cfg
    )[0]
    assert result.scores == {}
    assert result.combined_score == 0.0
    assert result.label == "AVOID"


def test_relative_breakout_compares_with_prior_40_day_high():
    idx = pd.date_range("2025-01-01", periods=70, freq="B")
    bench = _frame(n=70, drift=0.0, seed=50)
    bench.index = idx
    prices = bench.copy()
    prices["adj_close"] = 100.0
    prices["close"] = 100.0
    prices.loc[idx[-1], ["adj_close", "close", "open", "high", "low"]] = [
        102.0, 102.0, 102.0, 103.0, 101.0
    ]
    benchmark = bench.copy()
    benchmark["adj_close"] = 100.0
    result = RelativeBreakoutVsIndex().compute(
        SymbolContext("AAA", prices, idx[-1], benchmark=benchmark)
    )
    assert result.features["rel_proximity"] == 1.02


def test_sector_rotation_aligns_stock_sector_and_benchmark_sessions():
    idx = pd.date_range("2026-01-01", periods=20, freq="B")
    same = 100 * 1.01 ** np.arange(len(idx))
    base = pd.DataFrame({"adj_close": same}, index=idx)
    stock = base.drop(idx[-3])
    result = SectorRotationShort().compute(
        SymbolContext(
            "AAA", stock, idx[-1], benchmark=base, sector_index=base
        )
    )
    assert result.score is None
    assert abs(result.features["stock_5d_excess"]) < 1e-12


def test_fifty_two_week_returns_none_for_short_benchmark_not_nan():
    prices = _frame(n=300, drift=0.002, seed=12)
    benchmark = _frame(n=10, drift=0.001, seed=13)
    benchmark.index = prices.index[-10:]
    result = FiftyTwoWeek().compute(
        SymbolContext("AAA", prices, prices.index[-1], benchmark=benchmark)
    )
    assert result.score is None


def test_momentum_rank_uses_raw_return_not_clipped_score():
    """Two stocks both past the +50% clip (score exactly 100): the one with
    the far larger raw 12-1 return must out-rank the alphabetically-earlier
    one. Before the fix the saturated block sorted by ticker name."""
    bench = _frame(n=500, drift=0.0005, seed=99)
    # AAA gets the EXTREME return, BBB the modest one — under the old code
    # both clip to score 100 and the (value, symbol) tie-break hands the
    # alphabetically-later BBB the higher percentile. The raw-feature rank
    # must give AAA the top spot.
    ctxs = [
        SymbolContext(symbol="AAA", prices=_frame(drift=0.0060, seed=1), at=bench.index[-1], benchmark=bench),
        SymbolContext(symbol="BBB", prices=_frame(drift=0.0025, seed=2), at=bench.index[-1], benchmark=bench),
        SymbolContext(symbol="CCC", prices=_frame(drift=0.0000, seed=3), at=bench.index[-1], benchmark=bench),
    ]
    out = run_strategy(ctxs, MOMENTUM_BREAKOUT)
    by_sym = {s.symbol: s for s in out}
    mom_aaa = by_sym["AAA"].features["mom_12_1"]
    mom_bbb = by_sym["BBB"].features["mom_12_1"]
    assert mom_bbb > 0.5 and mom_aaa > mom_bbb  # both clipped at score level
    # Percentile (stored back into scores) must follow the raw return order.
    assert by_sym["AAA"].scores["momentum_12_1"] > by_sym["BBB"].scores["momentum_12_1"]


def test_momentum_12_1_skips_the_most_recent_completed_month():
    """A huge rally confined to the most recent month must NOT enter 12-1
    momentum when computed at the following month's start (the backtest's
    rebalance day). Before the fix the partial-month bucket made iloc[-2]
    'yesterday' → 12-0 momentum."""
    idx = pd.date_range("2024-01-01", "2026-07-01", freq="B")
    close = pd.Series(100.0, index=idx)
    rally = (idx >= "2026-06-01") & (idx <= "2026-06-30")
    close[rally] = 300.0  # +200% rally entirely inside June 2026
    close[idx > "2026-06-30"] = 300.0
    df = pd.DataFrame(
        {"open": close, "high": close, "low": close, "close": close,
         "adj_close": close, "volume": 1e6},
        index=idx,
    )
    at = pd.Timestamp("2026-07-01")  # first trading day: rebalance fires here
    ctx = SymbolContext(symbol="X", prices=df[df.index <= at], at=at)
    res = Momentum12_1().compute(ctx)
    # Skip-month excludes June's rally: numerator = May close (100) → mom ≈ 0.
    assert res.features["mom_12_1"] == 0.0
