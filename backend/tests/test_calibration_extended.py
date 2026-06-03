"""DB-free tests for the generalized (extended) calibration API. Factor-count
agnostic — derives counts from cal.ALGO_IDS / cal.EXTENDED_IDS so it survives factor
changes (e.g. residual_momentum promoted to scoring in Faz 4)."""
import numpy as np
import pandas as pd
import pytest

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

_K = len(EXTENDED_IDS)


def _frames(n_frames=24, n_syms=30, n_algos=_K, seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2022-09-01", periods=n_frames, freq="MS")
    out = []
    for d in dates:
        scores = rng.uniform(0, 100, size=(n_syms, n_algos))
        signal = scores[:, 0] / 100.0  # one column correlates with forward return
        fwd = 0.02 * (signal - 0.5) + rng.normal(0, 0.04, n_syms)
        out.append(Frame(
            date=d, regime="NORMAL", scores=scores, atr_pct=rng.uniform(1, 5, n_syms),
            sector_codes=rng.integers(0, 6, n_syms),
            symbol_codes=np.argsort(np.argsort(rng.permutation(n_syms))),
            fwd_ret=fwd, bench_ret=float(rng.normal(0.01, 0.03)),
        ))
    return out


def test_extended_ids_and_seed_weights():
    n_base = len(cal.ALGO_IDS)
    assert EXTENDED_IDS[:n_base] == list(cal.ALGO_IDS)
    assert EXTENDED_IDS[n_base:] == EXTENDED_ADDED == [
        "vol_filter", "low_risk_momentum", "quality_value_momentum"
    ]
    assert len(EXTENDED_DEFAULT_W) == n_base + len(EXTENDED_ADDED)
    assert abs(EXTENDED_DEFAULT_W.sum() - 1.0) < 1e-9
    assert 0 < EXTENDED_DEFAULT_W[n_base] < 0.05   # first added factor = small seed
    assert EXTENDED_DEFAULT_W.argmax() == 0         # momentum_12_1 still dominant


def test_optimize_infers_factor_count_and_normalizes():
    frames = _frames(seed=1)
    w, sharpe, trials = optimize(frames, n_random=200, seed=7, default_w=EXTENDED_DEFAULT_W)
    assert w.shape == (_K,)
    assert abs(w.sum() - 1.0) < 1e-9
    assert (w >= 0).all()
    assert isinstance(sharpe, float) and len(trials) > 0


def test_optimize_robust_infers_factor_count_and_normalizes():
    frames = _frames(seed=2)
    w, _ = optimize_robust(frames, n_random=200, seed=23, default_w=EXTENDED_DEFAULT_W)
    assert w.shape == (_K,)
    assert abs(w.sum() - 1.0) < 1e-9
    assert w[:4].sum() >= 0.55 - 1e-6  # core floor (first 4 factors)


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


def test_period_returns_apply_production_atr_soft_penalty():
    frame = Frame(
        date=pd.Timestamp("2024-01-01"),
        regime="BULL",
        scores=np.array([[90.0], [80.0], [75.0]], dtype=float),
        atr_pct=np.array([2.0, 7.0, 2.0], dtype=float),  # >5.5 → penalty demotes it below the 75-score name
        sector_codes=np.array([0, 1, 2], dtype=int),
        symbol_codes=np.array([0, 1, 2], dtype=int),
        fwd_ret=np.array([0.10, -0.40, 0.05], dtype=float),
        bench_ret=0.02,
    )

    port, _ = cal._period_returns([frame], np.array([1.0], dtype=float), top_n=2, cap=2)

    assert port == [pytest.approx(0.075)]


def test_production_default_w():
    # Faz4/H6: residual_momentum promoted to scoring (9 factors). DEFAULT_W need not sum
    # to 1.0 — the missing_as_zero combiner normalizes by Σweights.
    assert len(cal.ALGO_IDS) == len(cal.DEFAULT_W)
    assert "residual_momentum" in cal.ALGO_IDS
    assert cal.DEFAULT_W.sum() > 0
