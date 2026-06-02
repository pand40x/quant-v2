from __future__ import annotations

from datetime import datetime

import pymongo
from beanie import Document


class ForeignRatioSnapshot(Document):
    """Daily snapshot of İş Yatırım foreign-ownership ratio + recent change.
    Current value has no history → we accumulate daily to build a PIT series."""

    symbol: str
    date: datetime  # snapshot day (00:00)
    foreign_ratio: float | None = None  # %
    chg_1w: float | None = None  # bps
    chg_1m: float | None = None  # bps

    class Settings:
        name = "foreign_ratio_history"
        indexes = [pymongo.IndexModel([("symbol", 1), ("date", 1)], unique=True)]


class CapitalEvent(Document):
    """Dividend / rights / bonus event (date-stamped → PIT-safe)."""

    symbol: str
    event_date: datetime
    kind: str  # bedelli | bedelsiz | bedelli_bedelsiz | temettu | temettu_hisse | other
    rights_ratio: float | None = None  # bedelli oran (dilution)
    bonus_ratio: float | None = None
    cash_dividend_ratio: float | None = None

    class Settings:
        name = "capital_events"
        indexes = [pymongo.IndexModel([("symbol", 1), ("event_date", 1), ("kind", 1)], unique=True)]


class IsyFinancials(Document):
    """Annual financials from İş Yatırım MaliTablo, PIT-stamped (available_at)."""

    symbol: str
    fiscal_year: int
    period_end: datetime
    available_at: datetime  # period_end + disclosure delay (look-ahead-safe)
    financial_group: str = "XI_29"

    net_income: float | None = None
    total_revenue: float | None = None
    gross_profit: float | None = None
    total_assets: float | None = None
    current_assets: float | None = None
    current_liabilities: float | None = None
    total_liabilities: float | None = None
    long_term_debt: float | None = None
    operating_cash_flow: float | None = None
    equity: float | None = None

    class Settings:
        name = "isyatirim_financials"
        indexes = [pymongo.IndexModel([("symbol", 1), ("fiscal_year", 1)], unique=True)]
