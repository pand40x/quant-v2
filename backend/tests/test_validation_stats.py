"""H9: Probabilistic & Deflated Sharpe + embargo split. DB-free.
See docs/BRIEFING-QUANT-METHODS.md (H9), Bailey & López de Prado."""
from app.modules.backtest.calibration import (
    _norm_cdf,
    _norm_ppf,
    deflated_sharpe,
    probabilistic_sharpe,
    split,
)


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
