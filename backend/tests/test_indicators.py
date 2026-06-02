import numpy as np
import pandas as pd

from app.modules.algorithms.indicators import (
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


def test_max_drawdown_negative():
    s = pd.Series([100, 120, 60, 80])
    assert max_drawdown(s) == (60 / 120 - 1)


def test_atr_positive():
    idx = pd.date_range("2023-01-01", periods=50, freq="B")
    close = pd.Series(np.linspace(100, 150, 50), index=idx)
    df = pd.DataFrame({"high": close * 1.02, "low": close * 0.98, "close": close})
    assert atr(df) > 0
