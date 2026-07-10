"""Observability algos: None-gating + bank/insurance exclusion (DB-free)."""
import numpy as np
import pandas as pd

from app.modules.algorithms.base import SymbolContext
from app.modules.algorithms.observability.analyst import AnalystConsensus
from app.modules.algorithms.observability.low_risk_momentum import LowRiskMomentum
from app.modules.algorithms.observability.piotroski import PiotroskiFScore
from app.modules.algorithms.observability.quality_value_momentum import QualityValueMomentum


def _frame(n=200, drift=0.0015):
    idx = pd.date_range("2023-01-01", periods=n, freq="B")
    close = 100 * np.cumprod(1 + np.full(n, drift))
    return pd.DataFrame(
        {"open": close, "high": close * 1.01, "low": close * 0.99,
         "close": close, "adj_close": close, "volume": np.full(n, 2e6)},
        index=idx,
    )


GOOD = {
    "cur": {"net_income": 100, "total_assets": 1000, "operating_cash_flow": 150,
            "current_assets": 500, "current_liabilities": 250, "long_term_debt": 100,
            "gross_profit": 300, "total_revenue": 900, "shares": 1000},
    "prev": {"net_income": 80, "total_assets": 1000, "operating_cash_flow": 90,
             "current_assets": 400, "current_liabilities": 250, "long_term_debt": 150,
             "gross_profit": 250, "total_revenue": 850, "shares": 1000},
}


def test_piotroski_none_without_fundamentals():
    ctx = SymbolContext(symbol="X", prices=_frame(), at=_frame().index[-1], sector="Sanayi")
    assert PiotroskiFScore().compute(ctx).score is None


def test_piotroski_excludes_banks():
    df = _frame()
    ctx = SymbolContext(symbol="GARAN", prices=df, at=df.index[-1], sector="Banka", fundamentals=GOOD)
    assert PiotroskiFScore().compute(ctx).score is None


def test_piotroski_scores_with_good_fundamentals():
    df = _frame()
    ctx = SymbolContext(symbol="X", prices=df, at=df.index[-1], sector="Sanayi", fundamentals=GOOD)
    res = PiotroskiFScore().compute(ctx)
    assert res.score is not None and res.score >= 80  # improving across the board


def test_piotroski_does_not_renormalize_missing_criteria():
    df = _frame()
    partial = {
        "cur": {**GOOD["cur"], "gross_profit": None},
        "prev": {**GOOD["prev"], "gross_profit": None},
    }
    ctx = SymbolContext(
        symbol="X", prices=df, at=df.index[-1], sector="Sanayi", fundamentals=partial
    )
    result = PiotroskiFScore().compute(ctx)
    assert result.score is None
    assert result.features["fscore_evaluated"] == 8.0


def test_analyst_none_without_data():
    df = _frame()
    ctx = SymbolContext(symbol="X", prices=df, at=df.index[-1])
    assert AnalystConsensus().compute(ctx).score is None


def test_analyst_scores_with_upside():
    df = _frame()
    last = float(df["close"].iloc[-1])
    ctx = SymbolContext(symbol="X", prices=df, at=df.index[-1],
                        analyst={"target_mean": last * 1.3, "n_analysts": 10, "rec_key": "buy"})
    res = AnalystConsensus().compute(ctx)
    assert res.score is not None and res.score > 50


def test_low_risk_and_qvm_run():
    df = _frame()
    ctx = SymbolContext(symbol="X", prices=df, at=df.index[-1], sector="Sanayi", fundamentals=GOOD)
    assert LowRiskMomentum().compute(ctx).score is not None
    assert QualityValueMomentum().compute(ctx).score is not None


def test_qvm_none_when_net_income_missing():
    # Audit fix (Invariant 1): without net_income the quality+value legs are absent, so
    # QVM must return None — never a momentum-only partial score that fakes a multi-factor hit.
    df = _frame()
    funds = {"cur": {**GOOD["cur"], "net_income": None}}
    ctx = SymbolContext(symbol="X", prices=df, at=df.index[-1], sector="Sanayi", fundamentals=funds)
    assert QualityValueMomentum().compute(ctx).score is None


def test_qvm_none_on_nonpositive_total_assets():
    df = _frame()
    funds = {"cur": {**GOOD["cur"], "total_assets": 0}}
    ctx = SymbolContext(symbol="X", prices=df, at=df.index[-1], sector="Sanayi", fundamentals=funds)
    assert QualityValueMomentum().compute(ctx).score is None


def test_qvm_none_without_full_momentum_window():
    df = _frame(n=100)
    ctx = SymbolContext(
        symbol="X",
        prices=df,
        at=df.index[-1],
        sector="Sanayi",
        fundamentals=GOOD,
    )
    assert QualityValueMomentum().compute(ctx).score is None
