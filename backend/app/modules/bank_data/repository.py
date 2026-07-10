"""Persistence boundary for bank-ratio ingestion."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from pymongo import UpdateOne

from app.modules.universe.models import BankRatio


async def upsert_bank_ratios(rows: list[dict]) -> int:
    if not rows:
        return 0
    collection = BankRatio.get_pymongo_collection()
    await collection.bulk_write(
        [
            UpdateOne(
                {"symbol": row["symbol"], "period": row["period"]},
                {"$set": row},
                upsert=True,
            )
            for row in rows
        ],
        ordered=False,
    )
    return len(rows)


async def count_bank_ratios() -> int:
    return await BankRatio.find_all().count()


async def backfill_missing_availability(
    *,
    now: datetime,
    period_end_for: Callable[[str], datetime | None],
    available_at_for: Callable[[str, datetime], datetime],
) -> int:
    """Stamp legacy rows while keeping Mongo iteration and updates encapsulated."""
    collection = BankRatio.get_pymongo_collection()
    backfilled = 0
    async for row in collection.find({"available_at": None}):
        period = row.get("period", "")
        period_end = row.get("period_end") or period_end_for(period)
        if period_end is None:
            continue
        if period_end.tzinfo is None:
            period_end = period_end.replace(tzinfo=now.tzinfo)
        available_at = min(available_at_for(period, period_end), now)
        await collection.update_one(
            {"_id": row["_id"]},
            {"$set": {"period_end": period_end, "available_at": available_at}},
        )
        backfilled += 1
    return backfilled
