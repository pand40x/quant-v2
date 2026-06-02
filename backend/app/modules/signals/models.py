from __future__ import annotations

from datetime import datetime

import pymongo
from beanie import Document
from pydantic import Field


class Signal(Document):
    """Core output — one row per (strategy, mode, date, symbol)."""

    date: datetime
    symbol: str
    strategy_id: str = "momentum_breakout"
    mode: str = "live"
    run_id: str | None = None

    scores: dict[str, float] = Field(default_factory=dict)  # per-algo, observability included
    combined_score: float | None = None
    label: str = "AVOID"
    veto_reasons: list[str] = Field(default_factory=list)
    features: dict[str, float] = Field(default_factory=dict)
    regime: str | None = None

    last_price: float | None = None
    return_1d: float | None = None
    return_5d: float | None = None
    return_1m: float | None = None

    stop_loss: float | None = None
    take_profit: float | None = None
    exit_reason: str | None = None
    suggested_position_pct: float | None = None

    sector: str | None = None
    health: dict | None = None

    class Settings:
        name = "signals"
        indexes = [
            pymongo.IndexModel(
                [("strategy_id", 1), ("mode", 1), ("date", 1), ("symbol", 1)],
                unique=True,
            ),
            pymongo.IndexModel(
                [("strategy_id", 1), ("mode", 1), ("date", -1), ("combined_score", -1)]
            ),
            pymongo.IndexModel([("date", -1)]),
        ]
