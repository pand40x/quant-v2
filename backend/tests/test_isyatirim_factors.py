"""İş Yatırım / bank observability factors + tr-number parsing (DB-free)."""
import numpy as np
import pandas as pd

from app.modules.algorithms.base import SymbolContext
from app.modules.algorithms.observability.bank_quality import BankQuality
from app.modules.algorithms.observability.dilution_flag import DilutionFlag
from app.modules.algorithms.observability.foreign_flow import ForeignFlow
from app.modules.isyatirim.source import parse_tr_number


def _frame(n=60):
    idx = pd.date_range("2024-01-01", periods=n, freq="B")
    close = pd.Series(np.linspace(100, 120, n), index=idx)
    return pd.DataFrame({"open": close, "high": close, "low": close,
                         "close": close, "adj_close": close, "volume": np.full(n, 1e6)}, index=idx)


def test_parse_dot_decimal_not_thousands():
    assert parse_tr_number("22.06") == 22.06   # screener dot-decimal
    assert parse_tr_number("0.04") == 0.04
    assert parse_tr_number(447533961344) == 447533961344.0
    assert parse_tr_number("1.234,56") == 1234.56  # tr-format fallback
    assert parse_tr_number("") is None


def test_foreign_flow_none_without_data():
    ctx = SymbolContext(symbol="X", prices=_frame(), at=_frame().index[-1])
    assert ForeignFlow().compute(ctx).score is None


def test_foreign_flow_positive_inflow_high():
    ctx = SymbolContext(symbol="X", prices=_frame(), at=_frame().index[-1],
                        foreign={"foreign_ratio": 30.0, "chg_1w": 0.4, "chg_1m": 0.5})
    assert ForeignFlow().compute(ctx).score > 70


def test_dilution_clean_when_no_event():
    ctx = SymbolContext(symbol="X", prices=_frame(), at=_frame().index[-1])
    assert DilutionFlag().compute(ctx).score == 100.0


def test_dilution_penalised_when_recent_rights():
    ctx = SymbolContext(symbol="X", prices=_frame(), at=_frame().index[-1],
                        dilution={"months_since_rights": 2.0, "rights_ratio": 40.0})
    assert DilutionFlag().compute(ctx).score < 60


def test_bank_quality_banks_only():
    df = _frame()
    ratios = {"car_ratio": 0.17, "npl_ratio": 0.03, "roe": 0.35, "nim": 0.05, "cost_to_income": 0.45}
    non_bank = SymbolContext(symbol="X", prices=df, at=df.index[-1], sector="Sanayi", bank_ratios=ratios)
    assert BankQuality().compute(non_bank).score is None
    bank = SymbolContext(symbol="AKBNK", prices=df, at=df.index[-1], sector="Banka", bank_ratios=ratios)
    res = BankQuality().compute(bank)
    assert res.score is not None and res.score > 60
