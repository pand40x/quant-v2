"""Unit tests for the advanced position-health engine (pure, DB-less)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.modules.health.engine import HEALTH_WEIGHTS, compute_health, health_label


def _df(prices, vols=None) -> pd.DataFrame:
    idx = pd.date_range("2024-01-01", periods=len(prices), freq="D")
    data = {"adj_close": np.asarray(prices, dtype=float)}
    if vols is not None:
        data["volume"] = np.asarray(vols, dtype=float)
    return pd.DataFrame(data, index=idx)


def test_weights_sum_to_one():
    assert abs(sum(HEALTH_WEIGHTS.values()) - 1.0) < 1e-9
    assert len(HEALTH_WEIGHTS) == 6  # more than the legacy 3 components


def test_smooth_uptrend_outperforming_is_green():
    n = 140
    close = np.linspace(100, 200, n)  # smooth uptrend, ends at its high
    bench = np.linspace(100, 120, n)  # weaker benchmark
    vols = np.full(n, 1000.0)
    vols[-5:] = 1600.0  # rising participation
    h = compute_health(_df(close, vols), _df(bench))
    assert h is not None and h["score"] is not None
    assert h["label"] == "green"
    assert set(HEALTH_WEIGHTS) <= set(h["components"])  # all 6 surfaced


def test_smooth_downtrend_is_not_green():
    n = 140
    close = np.linspace(200, 100, n)  # smooth DOWNtrend (high R² but negative slope)
    bench = np.linspace(100, 130, n)  # benchmark rising
    vols = np.full(n, 1000.0)
    h = compute_health(_df(close, vols), _df(bench))
    assert h["label"] in ("red", "neutral")
    assert h["score"] < 50  # signed-R² + momentum + drawdown drag it down


def test_missing_benchmark_still_scores():
    n = 140
    close = np.linspace(100, 160, n)
    vols = np.full(n, 1000.0)
    h = compute_health(_df(close, vols), None)  # no benchmark → rel_strength None
    assert h is not None and h["score"] is not None
    assert h["components"]["rel_strength_60d"] is None  # renormalized over the other 5


def test_short_benchmark_does_not_poison_score_with_nan():
    close = np.linspace(100, 160, 140)
    h = compute_health(
        _df(close, np.full(140, 1000.0)), _df(np.linspace(100, 105, 10))
    )
    assert h is not None and h["score"] is not None
    assert np.isfinite(h["score"])
    assert h["components"]["rel_strength_60d"] is None


def test_insufficient_data_is_unknown():
    close = np.linspace(100, 110, 10)
    h = compute_health(_df(close), None)
    assert h is not None and h["score"] is None and h["label"] == "unknown"


def test_health_label_thresholds():
    assert health_label(None) == "unknown"
    assert health_label(80.0) == "green"
    assert health_label(70.0) == "neutral"
    assert health_label(50.0) == "neutral"
    assert health_label(35.0) == "neutral"
    assert health_label(34.9) == "red"
