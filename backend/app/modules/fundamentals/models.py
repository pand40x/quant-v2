from __future__ import annotations

from datetime import datetime

import pymongo
from beanie import Document


class Fundamentals(Document):
    """Annual fundamentals (one row per fiscal year) for Piotroski / QVM.
    release_date stamps when the report became public (period_end + ~90d)."""

    symbol: str
    fiscal_year: int
    period_end: datetime
    release_date: datetime

    net_income: float | None = None
    total_revenue: float | None = None
    gross_profit: float | None = None
    total_assets: float | None = None
    current_assets: float | None = None
    current_liabilities: float | None = None
    total_liabilities: float | None = None
    long_term_debt: float | None = None
    shares: float | None = None
    operating_cash_flow: float | None = None

    class Settings:
        name = "fundamentals"
        indexes = [pymongo.IndexModel([("symbol", 1), ("fiscal_year", 1)], unique=True)]


class AnalystData(Document):
    """Analyst consensus snapshot (upsert per symbol). Source: yfinance or isyatirim."""

    symbol: str
    company_name: str | None = None
    short_name: str | None = None
    target_mean: float | None = None
    n_analysts: int | None = None
    rec_key: str | None = None
    upside: float | None = None
    last_price: float | None = None
    source: str = "yfinance"
    fetched_at: datetime

    class Settings:
        name = "analyst_data"
        indexes = [pymongo.IndexModel([("symbol", 1)], unique=True)]
