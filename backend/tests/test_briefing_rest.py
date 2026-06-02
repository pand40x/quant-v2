"""H6/H7/H8 briefing-rest: residual momentum algo + sector-neutral rank + turnover. DB-free."""
import numpy as np
import pandas as pd

from app.modules.algorithms.base import SymbolContext
from app.modules.algorithms.observability.residual_momentum import ResidualMomentum
from app.modules.backtest.calibration import Frame, _returns_with_turnover, _sector_neutral_rank


def _px(series, idx):
    return pd.DataFrame(
        {"open": series, "high": series, "low": series, "close": series,
         "adj_close": series, "volume": 1.0e6},
        index=idx,
    )


def test_residual_momentum_needs_benchmark():
    idx = pd.date_range("2022-01-01", periods=300, freq="B")
    assert ResidualMomentum().compute(
        SymbolContext("X", _px(100.0, idx), idx[-1], benchmark=None)
    ).score is None


def test_residual_momentum_computes_with_benchmark():
    idx = pd.date_range("2021-01-01", periods=320, freq="B")
    rng = np.random.default_rng(3)
    b = 100 * np.cumprod(1 + rng.normal(0.0003, 0.01, 320))
    s = 100 * np.cumprod(1 + rng.normal(0.001, 0.012, 320))
    res = ResidualMomentum().compute(
        SymbolContext("X", _px(s, idx), idx[-1], benchmark=_px(b, idx))
    )
    assert res.score is not None and 0 <= res.score <= 100
    assert "resid_mom_12_1" in res.features and "beta_xu100" in res.features


def _frame(scores, sectors, syms, fwd=None):
    n = len(syms)
    return Frame(
        date=pd.Timestamp("2024-01-01"), regime="BULL", scores=scores,
        atr_pct=np.full(n, 2.0), sector_codes=np.array(sectors), symbol_codes=np.arange(n),
        fwd_ret=np.array(fwd if fwd is not None else [0.0] * n), bench_ret=0.0, symbols=tuple(syms),
    )


def test_sector_neutral_rank_within_sector():
    scores = np.array([[10.0], [20.0], [30.0], [40.0], [50.0], [60.0]])
    f = _frame(scores, [0, 0, 0, 1, 1, 1], ["A", "B", "C", "D", "E", "F"])
    out = _sector_neutral_rank([f], 0)[0].scores[:, 0]
    assert np.allclose(sorted(out[:3]), [0.0, 50.0, 100.0])   # sector 0 ranked internally
    assert np.allclose(sorted(out[3:]), [0.0, 50.0, 100.0])   # sector 1 ranked internally


def test_turnover_zero_when_picks_stable():
    scores = np.array([[90.0], [80.0], [70.0], [10.0], [10.0], [10.0]])
    frames = [_frame(scores, [0, 1, 2, 3, 4, 5], ["A", "B", "C", "D", "E", "F"]) for _ in range(4)]
    _, turn = _returns_with_turnover(frames, np.array([1.0]), top_n=3, cap=2, sell_band=None)
    assert turn == 0.0  # identical frames → same top-3 → no new names bought
