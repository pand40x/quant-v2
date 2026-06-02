from __future__ import annotations

from app.modules.universe.models import BankRatio, IndexMembership, SectorMap


async def sector_of(symbol: str) -> str | None:
    doc = await SectorMap.find_one(SectorMap.symbol == symbol)
    return doc.sector if doc else None


async def all_sectors() -> dict[str, str]:
    return {d.symbol: d.sector for d in await SectorMap.find_all().to_list()}


async def bank_ratio(symbol: str) -> BankRatio | None:
    return await BankRatio.find_one(BankRatio.symbol == symbol)


async def memberships() -> list[IndexMembership]:
    return await IndexMembership.find_all().to_list()
