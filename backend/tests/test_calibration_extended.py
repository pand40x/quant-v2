"""DB-free tests for the Phase-3 extended (11-factor) calibration API.

Builds synthetic Frame objects and checks that the generalized optimizer/evaluate
machinery infers the factor count from the frame score matrix, stays normalized,
and is deterministic for a fixed seed.
"""
import numpy as np
import pandas as pd

from app.modules.backtest import calibration as cal
from app.modules.backtest.calibration import (
    EXTENDED_ADDED,
    EXTENDED_DEFAULT_W,
    EXTENDED_IDS,
    Frame,
    evaluate,
    optimize,
    optimize_robust,
    weights_dict,
)


def _frames(n_frames=24, n_syms=30, n_algos=11, seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2022-09-01", periods=n_frames, freq="MS")
    out = []
    for d in dates:
        scores = rng.uniform(0, 100, size=(n_syms, n_algos))
        # one column carries signal correlated with forward return
        signal = scores[:, 0] / 100.0
        fwd = 0.02 * (signal - 0.5) + rng.normal(0, 0.04, n_syms)
        out.append(
            Frame(
                date=d,
                regime="NORMAL",
                scores=scores,
                atr_pct=rng.uniform(1, 5, n_syms),
                sector_codes=rng.integers(0, 6, n_syms),
                symbol_codes=np.argsort(np.argsort(rng.permutation(n_syms))),
                fwd_ret=fwd,
                bench_ret=float(rng.normal(0.01, 0.03)),
            )
        )
    return out


def test_extended_ids_and_seed_weights():
    assert EXTENDED_IDS[:8] == list(cal.ALGO_IDS)
    assert EXTENDED_IDS[8:] == EXTENDED_ADDED == [
        "vol_filter", "low_risk_momentum", "quality_value_momentum"
    ]
    assert len(EXTENDED_DEFAULT_W) == 11
    assert abs(EXTENDED_DEFAULT_W.sum() - 1.0) < 1e-9
    # added factors get small seed weights; core momentum stays the largest
    assert EXTENDED_DEFAULT_W[8] > 0 and EXTENDED_DEFAULT_W[8] < 0.05
    assert EXTENDED_DEFAULT_W.argmax() == 0  # momentum_12_1 still dominant


def test_optimize_infers_11_factors_and_normalizes():
    frames = _frames(n_algos=11, seed=1)
    w, sharpe, trials = optimize(frames, n_random=200, seed=7, default_w=EXTENDED_DEFAULT_W)
    assert w.shape == (11,)
    assert len(trials) > 0  # search trials collected for Deflated-Sharpe deflation
    assert abs(w.sum() - 1.0) < 1e-9
    assert (w >= 0).all()
    assert isinstance(sharpe, float)


def test_optimize_robust_infers_11_factors_and_normalizes():
    frames = _frames(n_algos=11, seed=2)
    w, _ = optimize_robust(frames, n_random=200, seed=23, default_w=EXTENDED_DEFAULT_W)
    assert w.shape == (11,)
    assert abs(w.sum() - 1.0) < 1e-9
    # core floor (first 4 factors) is respected
    assert w[:4].sum() >= 0.55 - 1e-6


def test_optimize_is_deterministic():
    frames = _frames(seed=3)
    w1, _, _ = optimize(frames, n_random=200, seed=7, default_w=EXTENDED_DEFAULT_W)
    w2, _, _ = optimize(frames, n_random=200, seed=7, default_w=EXTENDED_DEFAULT_W)
    assert np.allclose(w1, w2)


def test_evaluate_and_weights_dict_for_extended():
    frames = _frames(seed=4)
    m = evaluate(frames, EXTENDED_DEFAULT_W)
    assert {"cagr", "sharpe", "vol_annual"} <= set(m)
    wd = weights_dict(EXTENDED_DEFAULT_W, EXTENDED_IDS)
    assert set(wd) == set(EXTENDED_IDS)
    assert abs(sum(wd.values()) - 1.0) < 1e-3


def test_eight_factor_default_w_unchanged():
    # the existing 8-factor API must be untouched
    assert len(cal.ALGO_IDS) == 8
    assert len(cal.DEFAULT_W) == 8
    assert abs(cal.DEFAULT_W.sum() - 1.0) < 1e-9
