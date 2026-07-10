"""Orchestration for official listing lifecycle ingestion."""
from __future__ import annotations

import asyncio

from app.core.db import init_db
from app.modules.universe.listing_source import fetch_listing_periods
from app.modules.universe.repository import upsert_listing_period


async def ingest_listing_periods() -> dict:
    await init_db()
    rows = await asyncio.to_thread(fetch_listing_periods)
    for row in rows:
        await upsert_listing_period(row)
    return {
        "rows": len(rows),
        "delisted": sum(row["delisted_at"] is not None for row in rows),
        "source": "borsa_istanbul_official",
    }
