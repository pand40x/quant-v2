"""H2/H3/H4/H5 factor-engineering: frame transforms + new factor algos. DB-free."""
import numpy as np
import pandas as pd

from app.modules.algorithms.base import SymbolContext
from app.modules.algorithms.observability.gross_profitability import GrossProfitability
from app.modules.algorithms.observability.low_volatility import LowVolatility
from app.modules.backtest.calibration import Frame, _transform_cols


def _frame(scores):
    n = scores.shape[0]
    return Frame(
        date=pd.Timestamp("2024-01-01"), regime="BULL", scores=scores,
        atr_pct=np.full(n, 2.0), sector_codes=np.zeros(n, dtype=int),
        symbol_codes=np.arange(n), fwd_ret=np.zeros(n), bench_ret=0.0,
    )


def test_transform_rank_gives_percentiles():
    scores = np.array([[10.0], [30.0], [20.0], [40.0]])
    out = _transform_cols([_frame(scores)], [0], "rank")[0].scores[:, 0]
    assert np.allclose(sorted(out.tolist()), [0.0, 100 / 3, 200 / 3, 100.0])
    assert out[3] == 100.0 and out[0] == 0.0  # highest raw → 100, lowest → 0


def test_transform_zscore_in_range():
    scores = np.random.default_rng(0).uniform(0, 100, size=(50, 1))
    out = _transform_cols([_frame(scores)], [0], "zscore")[0].scores[:, 0]
    assert out.min() >= 0.0 and out.max() <= 100.0
    assert abs(float(np.median(out)) - 50.0) < 15.0  # roughly centered


def test_transform_preserves_nan():
    scores = np.array([[10.0], [np.nan], [20.0], [30.0]])
    out = _transform_cols([_frame(scores)], [0], "rank")[0].scores[:, 0]
    assert np.isnan(out[1])


def _px(series, idx):
    return pd.DataFrame(
        {"open": series, "high": series, "low": series, "close": series,
         "adj_close": series, "volume": 1.0e6},
        index=idx,
    )


def test_gross_profitability_excludes_banks_and_computes():
    idx = pd.date_range("2024-01-01", periods=5, freq="B")
    px = _px(1.0, idx)
    funds = {"cur": {"gross_profit": 50.0, "total_assets": 100.0}}
    assert GrossProfitability().compute(
        SymbolContext("X", px, idx[-1], sector="Banka", fundamentals=funds)
    ).score is None
    res = GrossProfitability().compute(
        SymbolContext("Y", px, idx[-1], sector="Sanayi", fundamentals=funds)
    )
    assert res.score is not None and abs(res.features["gp_to_assets"] - 0.5) < 1e-9


def test_low_volatility_lower_vol_scores_higher():
    idx = pd.date_range("2023-01-01", periods=200, freq="B")
    calm = pd.Series(100 * np.cumprod(1 + np.random.default_rng(1).normal(0, 0.005, 200)), index=idx)
    wild = pd.Series(100 * np.cumprod(1 + np.random.default_rng(1).normal(0, 0.04, 200)), index=idx)
    cs = LowVolatility().compute(SymbolContext("Z", _px(calm, idx), idx[-1])).score
    ws = LowVolatility().compute(SymbolContext("Z", _px(wild, idx), idx[-1])).score
    assert cs is not None and ws is not None and cs > ws
