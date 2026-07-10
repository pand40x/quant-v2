"""İş Yatırım / bank observability factors + tr-number parsing (DB-free)."""
import numpy as np
import pandas as pd
import pytest

from app.modules.algorithms.base import SymbolContext
from app.modules.algorithms.observability.bank_quality import BankQuality
from app.modules.algorithms.observability.dilution_flag import DilutionFlag
from app.modules.algorithms.observability.foreign_flow import ForeignFlow
from app.modules.bank_data.ingest import parse_tbb_excel
from app.modules.data_health.repository import (
    bank_ratio_pit_violation_query,
    capital_event_range_violation_query,
)
from app.modules.isyatirim.ingest import _non_negative_ratio
from app.modules.isyatirim.source import parse_tr_number
from app.modules.universe.seed import bank_ratio_seed_dates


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


def test_capital_event_sanitizer_keeps_large_positive_values():
    assert _non_negative_ratio(6106.89655) == 6106.89655
    assert _non_negative_ratio("1660") == 1660.0
    assert _non_negative_ratio(-174.0) is None
    assert _non_negative_ratio("") is None


def test_capital_event_range_check_only_flags_negative_values():
    q = capital_event_range_violation_query()
    assert {"cash_dividend_ratio": {"$gt": 1000}} not in q["$or"]
    assert {"bonus_ratio": {"$gt": 1000}} not in q["$or"]
    assert {"rights_ratio": {"$gt": 1000}} not in q["$or"]
    assert {"cash_dividend_ratio": {"$lt": 0}} in q["$or"]
    assert {"bonus_ratio": {"$lt": 0}} in q["$or"]
    assert {"rights_ratio": {"$lt": 0}} in q["$or"]


def test_bank_ratio_seed_dates_are_point_in_time_stamped():
    period_end, available_at = bank_ratio_seed_dates("2026Q1")
    assert period_end.isoformat() == "2026-03-31T00:00:00+00:00"
    assert available_at.isoformat() == "2026-05-15T00:00:00+00:00"


def test_bank_ratio_pit_check_flags_future_or_inverted_dates():
    now = pd.Timestamp("2026-06-03", tz="UTC").to_pydatetime()
    q = bank_ratio_pit_violation_query(now)
    assert {"available_at": {"$gt": now}} in q["$or"]
    assert {"$expr": {"$gt": ["$period_end", "$available_at"]}} in q["$or"]


def test_parse_tbb_annual_ratio_workbook_merges_metric_sheets(tmp_path):
    path = tmp_path / "tbb_secilmis_rasyolar_2024.xlsx"

    def sheet(metric_a, value_a, metric_b=None, value_b=None):
        return pd.DataFrame([
            ["", "", "", ""],
            ["", metric_a, "", metric_b or ""],
            ["", 2024, 2023, 2024 if metric_b else ""],
            ["Akbank T.A.Ş.", value_a, value_a - 1, value_b or ""],
        ])

    with pd.ExcelWriter(path) as writer:
        sheet("Sermaye Yeterliliği Oranı", 21.0).to_excel(
            writer, sheet_name="Sermaye Yeterliliği", index=False, header=False
        )
        sheet("Donuk Alacaklar / Toplam Krediler", 3.5).to_excel(
            writer, sheet_name="Aktif Kalitesi", index=False, header=False
        )
        sheet("Ortalama Aktif Karlılığı", 1.9, "Ortalama Özkaynak Karlılığı", 18.7).to_excel(
            writer, sheet_name="Karlılık", index=False, header=False
        )
        sheet(
            "Özel Karşılıklar Sonrası Net Faiz Geliri / Toplam Varlıklar",
            1.65,
            "Diğer Faaliyet Giderleri / Faaliyet Brüt Karı",
            28.85,
        ).to_excel(writer, sheet_name="Gelir-Gider Yapısı", index=False, header=False)

    docs = parse_tbb_excel(str(path), "2024Y", pd.Timestamp("2024-12-31", tz="UTC").to_pydatetime())
    assert len(docs) == 1
    assert docs[0]["symbol"] == "AKBNK"
    assert docs[0]["car_ratio"] == 0.21
    assert docs[0]["npl_ratio"] == 0.035
    assert docs[0]["roa"] == 0.019
    assert docs[0]["roe"] == 0.187
    assert docs[0]["nim"] == 0.0165
    assert docs[0]["cost_to_income"] == pytest.approx(0.2885)


def test_foreign_flow_none_without_data():
    ctx = SymbolContext(symbol="X", prices=_frame(), at=_frame().index[-1])
    assert ForeignFlow().compute(ctx).score is None


def test_foreign_flow_positive_inflow_high():
    ctx = SymbolContext(symbol="X", prices=_frame(), at=_frame().index[-1],
                        foreign={"foreign_ratio": 30.0, "chg_1w": 0.4, "chg_1m": 0.5})
    assert ForeignFlow().compute(ctx).score > 70


def test_dilution_unknown_when_no_coverage_marker():
    ctx = SymbolContext(symbol="X", prices=_frame(), at=_frame().index[-1])
    assert DilutionFlag().compute(ctx).score is None


def test_dilution_penalised_when_recent_rights():
    ctx = SymbolContext(symbol="X", prices=_frame(), at=_frame().index[-1],
                        dilution={"months_since_rights": 2.0, "rights_ratio": 40.0})
    assert DilutionFlag().compute(ctx).score < 60


def test_bank_quality_banks_only():
    df = _frame()
    ratios = {
        "car_ratio": 0.17,
        "npl_ratio": 0.03,
        "roe": 0.35,
        "roa": 0.02,
        "nim": 0.05,
        "cost_to_income": 0.45,
    }
    non_bank = SymbolContext(symbol="X", prices=df, at=df.index[-1], sector="Sanayi", bank_ratios=ratios)
    assert BankQuality().compute(non_bank).score is None
    bank = SymbolContext(symbol="AKBNK", prices=df, at=df.index[-1], sector="Banka", bank_ratios=ratios)
    res = BankQuality().compute(bank)
    assert res.score is not None and res.score > 60


def test_bank_quality_does_not_renormalize_partial_ratio_set():
    df = _frame()
    bank = SymbolContext(
        symbol="AKBNK",
        prices=df,
        at=df.index[-1],
        sector="Banka",
        bank_ratios={"car_ratio": 0.20, "npl_ratio": 0.02},
    )
    result = BankQuality().compute(bank)
    assert result.score is None
    assert result.features["bank_quality_evaluated"] == 2.0
