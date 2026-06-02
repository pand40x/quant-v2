from __future__ import annotations

from datetime import datetime

import pymongo
from beanie import Document
from pydantic import Field


class PriceBar(Document):
    """Daily OHLCV for stocks, the index (XU100), USDTRY and SYNTH_* sector indices."""

    symbol: str
    ts: datetime
    open: float
    high: float
    low: float
    close: float
    adj_close: float
    volume: float
    flags: list[str] = Field(default_factory=list)

    class Settings:
        name = "prices"
        indexes = [
            pymongo.IndexModel([("symbol", 1), ("ts", 1)], unique=True),
            pymongo.IndexModel([("ts", -1)]),
        ]
