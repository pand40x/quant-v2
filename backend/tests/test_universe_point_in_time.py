from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO
from zipfile import ZipFile

import openpyxl
import pandas as pd

from app.modules.universe.listing_source import parse_listing_workbook
from app.modules.universe.resolve import resolve_universe


def _prices(index: pd.DatetimeIndex) -> pd.DataFrame:
    return pd.DataFrame(
        {"close": [100.0] * len(index), "volume": [100_000.0] * len(index)},
        index=index,
    )


def test_resolver_rejects_stale_symbol_on_reference_calendar():
    calendar = pd.date_range("2026-01-01", periods=25, freq="B")
    panel = {
        "FRESH": _prices(calendar),
        "STALE": _prices(calendar[:-1]),
    }
    out = resolve_universe(
        ["FRESH", "STALE"],
        panel,
        calendar[-1],
        reference_calendar=calendar,
    )
    assert out == ["FRESH"]


def test_resolver_applies_listing_lifecycle_at_asof_date():
    calendar = pd.date_range("2026-01-01", periods=25, freq="B")
    panel = {symbol: _prices(calendar) for symbol in ("ACTIVE", "FUTURE", "DELISTED")}
    periods = {
        "ACTIVE": {"listed_at": datetime(2020, 1, 1, tzinfo=UTC), "delisted_at": None},
        "FUTURE": {"listed_at": datetime(2027, 1, 1, tzinfo=UTC), "delisted_at": None},
        "DELISTED": {
            "listed_at": datetime(2020, 1, 1, tzinfo=UTC),
            "delisted_at": datetime(2025, 12, 31, tzinfo=UTC),
        },
    }
    out = resolve_universe(
        list(panel),
        panel,
        calendar[-1],
        reference_calendar=calendar,
        listing_periods=periods,
    )
    assert out == ["ACTIVE"]


def test_official_listing_xlsx_parser_normalizes_equity_ticker():
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["FIRST", "CURRENT", "NAME", "LISTED", "FIRST TRADE", "PRICE"])
    sheet.append(
        [
            "ABC.E",
            "ABCD.E",
            "Example A.S.",
            datetime(2024, 1, 2),
            datetime(2024, 1, 3),
            10.0,
        ]
    )
    sheet.append(["FUND.F1", "FUND.F1", "Fund", None, datetime(2024, 1, 3), 1.0])
    xlsx = BytesIO()
    workbook.save(xlsx)
    outer = BytesIO()
    with ZipFile(outer, "w") as archive:
        archive.writestr("ilkislem.xlsx", xlsx.getvalue())

    rows = parse_listing_workbook(outer.getvalue())
    assert list(rows) == ["ABCD"]
    assert rows["ABCD"]["listed_at"] == datetime(2024, 1, 3, tzinfo=UTC)
