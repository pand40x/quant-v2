from __future__ import annotations

from datetime import datetime

import pymongo
from beanie import Document


class SectorMap(Document):
    symbol: str
    sector: str
    subsector: str | None = None

    class Settings:
        name = "sectors"
        indexes = [pymongo.IndexModel([("symbol", 1)], unique=True)]


class IndexMembership(Document):
    symbol: str
    joined_at: datetime
    left_at: datetime | None = None
    confidence: str = "medium"
    source: str = "seed"

    class Settings:
        name = "index_membership"
        indexes = [pymongo.IndexModel([("symbol", 1), ("joined_at", 1)], unique=True)]


class ListingPeriod(Document):
    """Official Borsa İstanbul equity trading lifecycle by current ticker."""

    symbol: str
    listed_at: datetime
    delisted_at: datetime | None = None
    company_name: str | None = None
    source: str = "borsa_istanbul"

    class Settings:
        name = "listing_periods"
        indexes = [pymongo.IndexModel([("symbol", 1)], unique=True)]


class BankRatio(Document):
    symbol: str
    period: str  # e.g. 2026Q1
    npl_ratio: float | None = None
    car_ratio: float | None = None
    nim: float | None = None
    cost_to_income: float | None = None
    roe: float | None = None
    roa: float | None = None
    # PIT: when this row became public (period-end + disclosure delay). None = seed/unknown.
    period_end: datetime | None = None
    available_at: datetime | None = None
    source: str = "seed"

    class Settings:
        name = "bank_quarterly_ratios"
        indexes = [pymongo.IndexModel([("symbol", 1), ("period", 1)], unique=True)]
