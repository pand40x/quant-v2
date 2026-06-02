"""Determinism regression tests (DB-free).

Guards invariant #6: deterministic `(value, symbol)` tie-break. Asserts the live
scoring pipeline produces bit-identical combined scores, labels and per-algo scores
regardless of input ordering — including a forced cross-sectional tie — and that the
`missing_as_zero` combiner is invariant to dict key order. See docs/REPORT-DETERMINISM.md.
"""
import itertools

import numpy as np
import pandas as pd

from app.modules.algorithms.base import SymbolContext
from app.modules.pipeline.runner import run_strategy
from app.modules.strategy.builtin import MOMENTUM_BREAKOUT
from app.modules.strategy.combiners import combine_missing_as_zero


def _frame(n=500, drift=0.001, seed=0, start=100.0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2022-01-01", periods=n, freq="B")
    close = start * np.cumprod(1 + rng.normal(drift, 0.01, n))
    return pd.DataFrame(
        {"open": close, "high": close * 1.01, "low": close * 0.99,
         "close": close, "adj_close": close, "volume": rng.uniform(1e6, 5e6, n)},
        index=idx,
    )


def _fingerprint(scored):
    """Full per-symbol fingerprint in output (ranked) order."""
    return [
        (
            s.symbol,
            s.combined_score,
            s.label,
            tuple(sorted((k, round(float(v), 10)) for k, v in s.scores.items())),
        )
        for s in scored
    ]


def test_pipeline_bit_identical_under_input_permutation():
    """Same symbol set, any input order → identical scores, labels and rank order.

    CCC and DDD share an identical price path → exact cross-sectional momentum tie,
    so this also asserts the (value, symbol) tie-break is stable under permutation.
    """
    bench = _frame(n=500, drift=0.0005, seed=99)
    at = bench.index[-1]
    ctxs = [
        SymbolContext(symbol="AAA", prices=_frame(drift=0.003, seed=1), at=at, benchmark=bench),
        SymbolContext(symbol="BBB", prices=_frame(drift=0.0, seed=2), at=at, benchmark=bench),
        SymbolContext(symbol="CCC", prices=_frame(drift=0.0015, seed=5), at=at, benchmark=bench),
        SymbolContext(symbol="DDD", prices=_frame(drift=0.0015, seed=5), at=at, benchmark=bench),
    ]
    base = _fingerprint(run_strategy(ctxs, MOMENTUM_BREAKOUT))
    for perm in itertools.permutations(ctxs):
        assert _fingerprint(run_strategy(list(perm), MOMENTUM_BREAKOUT)) == base


def test_combiner_invariant_to_key_order():
    """missing_as_zero is a weighted mean → key order only changes float-summation
    order, which must not materially move the result (deterministic to ~1e-9)."""
    weights = MOMENTUM_BREAKOUT.weights
    rng = np.random.default_rng(0)
    scores = {k: float(rng.uniform(0, 100)) for k in weights}
    ref = combine_missing_as_zero(scores, weights)
    assert ref is not None
    for perm in itertools.islice(itertools.permutations(list(weights)), 2000):
        out = combine_missing_as_zero({k: scores[k] for k in perm}, {k: weights[k] for k in perm})
        assert out is not None and abs(out - ref) < 1e-9
