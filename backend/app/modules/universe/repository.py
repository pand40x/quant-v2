from __future__ import annotations

from datetime import datetime

from app.modules.universe.models import BankRatio, IndexMembership, SectorMap

BLACKLIST_SECTORS = {"Tekstil", "Teknoloji", "Çimento", "İlaç / Sağlık"}


async def upsert_sector(symbol: str, sector: str, subsector: str | None) -> None:
    await SectorMap.find_one(SectorMap.symbol == symbol).upsert(
        {"$set": {"sector": sector, "subsector": subsector}},
        on_insert=SectorMap(symbol=symbol, sector=sector, subsector=subsector),
    )


async def upsert_membership(
    symbol: str,
    joined_at: datetime,
    left_at: datetime | None,
    confidence: str,
    source: str,
) -> None:
    await IndexMembership.find_one(
        IndexMembership.symbol == symbol,
        IndexMembership.joined_at == joined_at,
    ).upsert(
        {"$set": {"left_at": left_at, "confidence": confidence}},
        on_insert=IndexMembership(
            symbol=symbol,
            joined_at=joined_at,
            left_at=left_at,
            confidence=confidence,
            source=source,
        ),
    )


async def upsert_seed_bank_ratio(row: dict) -> None:
    await BankRatio.find_one(
        BankRatio.symbol == row["symbol"],
        BankRatio.period == row["period"],
    ).upsert(
        {"$set": {key: value for key, value in row.items() if key not in {"symbol", "period"}}},
        on_insert=BankRatio(**row),
    )


async def scoring_universe() -> list[str]:
    """Symbols eligible for scoring: all sector-mapped symbols minus blacklist."""
    symbols = [
        document.symbol
        for document in await SectorMap.find_all().to_list()
        if document.sector not in BLACKLIST_SECTORS
    ]
    return sorted(set(symbols))


async def all_seed_symbols() -> list[str]:
    return sorted({document.symbol for document in await SectorMap.find_all().to_list()})


async def sector_of(symbol: str) -> str | None:
    doc = await SectorMap.find_one(SectorMap.symbol == symbol)
    return doc.sector if doc else None


async def all_sectors() -> dict[str, str]:
    return {d.symbol: d.sector for d in await SectorMap.find_all().to_list()}


async def bank_ratio(symbol: str) -> BankRatio | None:
    return await BankRatio.find_one(BankRatio.symbol == symbol)


async def load_bank_ratios_map(at: datetime | None = None) -> dict[str, dict]:
    """Latest available bank ratios per symbol. PIT: rows with available_at use
    available_at <= at; seed rows (available_at None) are always eligible."""
    rows = await BankRatio.find_all().to_list()
    best: dict[str, BankRatio] = {}
    for r in rows:
        if at is not None and r.available_at is not None and r.available_at.replace(tzinfo=None) > at.replace(tzinfo=None):
            continue
        cur = best.get(r.symbol)
        if cur is None or r.period > cur.period:  # period string sorts chronologically (YYYYQn)
            best[r.symbol] = r
    return {
        s: {"car_ratio": r.car_ratio, "npl_ratio": r.npl_ratio, "roe": r.roe, "roa": r.roa,
            "nim": r.nim, "cost_to_income": r.cost_to_income}
        for s, r in best.items()
    }


async def memberships() -> list[IndexMembership]:
    return await IndexMembership.find_all().to_list()
