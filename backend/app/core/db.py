"""Beanie/Mongo initialisation. The ONLY place that knows the full model set."""
from __future__ import annotations

from beanie import init_beanie
from pymongo import AsyncMongoClient

from app.core.config import settings
from app.modules.backtest.models import (
    BacktestRun,
    CalibrationRun,
    HorizonRun,
    ResearchRun,
    WeightAbRun,
)
from app.modules.fundamentals.models import AnalystData, Fundamentals
from app.modules.isyatirim.models import CapitalEvent, ForeignRatioSnapshot, IsyFinancials
from app.modules.market_data.models import PriceBar
from app.modules.ops.models import JobRun
from app.modules.signals.models import Signal
from app.modules.universe.models import BankRatio, IndexMembership, ListingPeriod, SectorMap

DOCUMENT_MODELS = [
    PriceBar, Signal, SectorMap, IndexMembership, ListingPeriod, BankRatio,
    BacktestRun, CalibrationRun, HorizonRun, WeightAbRun, ResearchRun, Fundamentals, AnalystData,
    ForeignRatioSnapshot, CapitalEvent, IsyFinancials, JobRun,
]

_client: AsyncMongoClient | None = None


def get_client() -> AsyncMongoClient:
    global _client
    if _client is None:
        _client = AsyncMongoClient(settings.mongo_uri)
    return _client


async def init_db() -> None:
    client = get_client()
    await init_beanie(database=client[settings.mongo_db], document_models=DOCUMENT_MODELS)


async def close_db() -> None:
    """Release the AsyncMongoClient + its pool on shutdown (deterministic cleanup)."""
    global _client
    if _client is not None:
        await _client.close()
        _client = None
