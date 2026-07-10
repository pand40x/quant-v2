"""H9: Probabilistic & Deflated Sharpe + embargo split. DB-free.
See docs/BRIEFING-QUANT-METHODS.md (H9), Bailey & López de Prado."""
import numpy as np
import pandas as pd
import pytest

from app.modules.backtest.calibration import (
    Frame,
    _execution_evidence_safe,
    _norm_cdf,
    _norm_ppf,
    _spearman,
    _trial_stats,
    _years,
    deflated_sharpe,
    probabilistic_sharpe,
    split,
    split_train_validation_test,
)


def test_frame_years_include_the_last_forward_return_period():
    dates = pd.date_range("2025-01-01", periods=13, freq="MS")
    frames = [
        Frame(
            date=dates[i],
            period_end=dates[i + 1],
            regime="BULL",
            scores=np.array([[80.0]]),
            atr_pct=np.array([2.0]),
            sector_codes=np.array([0]),
            symbol_codes=np.array([0]),
            fwd_ret=np.array([0.01]),
            bench_ret=0.0,
        )
        for i in range(12)
    ]
    assert _years(frames) == pytest.approx(1.0, abs=0.002)


def test_execution_gate_checks_only_selected_test_positions():
    frame = Frame(
        date=pd.Timestamp("2026-01-01"),
        regime="BULL",
        scores=np.array([[80.0], [70.0]]),
        atr_pct=np.array([2.0, 2.0]),
        sector_codes=np.array([0, 1]),
        symbol_codes=np.array([0, 1]),
        fwd_ret=np.array([0.1, 0.1]),
        bench_ret=0.0,
        execution_valid=np.array([False, True]),
    )
    assert not _execution_evidence_safe([frame], np.array([1.0]), top_n=1, cap=1)
    frame.execution_valid = np.array([True, False])
    assert _execution_evidence_safe([frame], np.array([1.0]), top_n=1, cap=1)


def test_spearman_uses_average_tie_ranks_and_rejects_constant_input():
    assert _spearman(np.ones(5), np.arange(5.0)) == 0.0
    tied = np.array([1.0, 1.0, 2.0, 3.0])
    assert _spearman(tied, tied) == pytest.approx(1.0)


def test_effective_trial_count_collapses_duplicate_return_paths():
    stats = _trial_stats(
        [1.0, 1.0, 0.5],
        [[0.01, 0.02, -0.01], [0.01, 0.02, -0.01], [-0.01, 0.01, 0.02]],
    )
    assert len(stats) == 3
    assert stats.unique_n == 2
    assert 1 <= stats.effective_n <= 2


def test_three_way_split_embargoes_both_boundaries():
    frames = list(range(40))
    train, validation, test = split_train_validation_test(frames)
    assert train[-1] == 21
    assert validation[0] == 23 and validation[-1] == 29
    assert test[0] == 31


def test_norm_cdf_known_points():
    assert abs(_norm_cdf(0.0) - 0.5) < 1e-12
    assert abs(_norm_cdf(1.959963985) - 0.975) < 1e-4


def test_norm_ppf_roundtrip():
    for p in (0.01, 0.25, 0.5, 0.84, 0.975, 0.999):
        assert abs(_norm_cdf(_norm_ppf(p)) - p) < 1e-6


def test_psr_zero_sharpe_is_half():
    # P(true Sharpe > 0 | observed Sharpe == 0) == 0.5
    assert abs(probabilistic_sharpe(0.0, 60, 0.0, 3.0, 0.0) - 0.5) < 1e-9


def test_psr_monotonic_in_sharpe():
    lo = probabilistic_sharpe(0.1, 60, 0.0, 3.0)
    hi = probabilistic_sharpe(0.4, 60, 0.0, 3.0)
    assert 0.5 < lo < hi <= 1.0


def test_dsr_penalizes_many_trials():
    """Selecting the best of many trials must lower the pass-probability vs the
    naive PSR (this is the anti-overfit gate)."""
    sr, n = 0.4, 60
    psr = probabilistic_sharpe(sr, n, 0.0, 3.0, 0.0)
    dsr = deflated_sharpe(sr, n, 0.0, 3.0, n_trials=2000, sr_var=0.05)
    assert dsr < psr


def test_embargo_split_drops_boundary_frames():
    frames = list(range(20))
    tr, te = split(frames, 0.6, embargo=2)
    assert tr == list(range(12))      # first 60%
    assert te == list(range(14, 20))  # boundary 2 frames embargoed
