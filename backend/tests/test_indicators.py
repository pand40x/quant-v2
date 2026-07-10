import numpy as np
import pandas as pd

from app.modules.algorithms.indicators import (
    adjusted_ohlc,
    atr,
    max_drawdown,
    pct_return,
    relative_strength,
    score_high,
    score_low,
)


def test_score_high_clamps():
    assert score_high(5, 0, 10) == 50.0
    assert score_high(-5, 0, 10) == 0.0
    assert score_high(20, 0, 10) == 100.0
    assert score_low(0, 0, 10) == 100.0


def test_pct_return():
    s = pd.Series([100.0, 110.0])
    assert abs(pct_return(s, 1) - 0.10) < 1e-9


def test_relative_strength_equal_to_index_is_one():
    s = pd.Series(np.linspace(100, 200, 100))
    assert abs(relative_strength(s, s, 60) - 1.0) < 1e-9


def test_relative_strength_aligns_missing_sessions():
    idx = pd.date_range("2025-01-01", periods=70, freq="B")
    same_path = pd.Series(100 * 1.01 ** np.arange(70), index=idx)
    stock = same_path.drop(idx[15])
    assert abs(relative_strength(stock, same_path, 60) - 1.0) < 1e-12


def test_adjusted_ohlc_uses_adj_close_basis():
    df = pd.DataFrame(
        {
            "open": [100.0],
            "high": [110.0],
            "low": [90.0],
            "close": [100.0],
            "adj_close": [80.0],
            "volume": [1_000.0],
        }
    )
    adjusted = adjusted_ohlc(df)
    assert adjusted.loc[0, "close"] == 80.0
    assert adjusted.loc[0, "high"] == 88.0
    assert adjusted.loc[0, "volume"] == 1_000.0


def test_max_drawdown_negative():
    s = pd.Series([100, 120, 60, 80])
    assert max_drawdown(s) == (60 / 120 - 1)


def test_atr_positive():
    idx = pd.date_range("2023-01-01", periods=50, freq="B")
    close = pd.Series(np.linspace(100, 150, 50), index=idx)
    df = pd.DataFrame({"high": close * 1.02, "low": close * 0.98, "close": close})
    assert atr(df) > 0


def test_monthly_resample_drops_in_progress_month():
    import pandas as pd

    from app.modules.algorithms.indicators import monthly_resample

    idx = pd.date_range("2026-01-01", "2026-07-01", freq="B")
    s = pd.Series(range(len(idx)), index=idx, dtype=float)
    m = monthly_resample(s)
    # 2026-07-01 is mid-bucket → July dropped; June (complete) is last.
    assert m.index[-1] == pd.Timestamp("2026-06-30")

    # When the last bar IS the business month-end, the bucket is complete.
    s2 = s[s.index <= "2026-06-30"]
    m2 = monthly_resample(s2)
    assert m2.index[-1] == pd.Timestamp("2026-06-30")
