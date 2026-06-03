"""Synthetic, DB-free test of the engine: None-gating, determinism, ranking."""
import numpy as np
import pandas as pd

from app.modules.algorithms.base import SymbolContext
from app.modules.algorithms.scoring.momentum_12_1 import Momentum12_1
from app.domain.types import AlgorithmResult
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
