from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.config import settings
from app.modules.universe.models import BankRatio, IndexMembership, ListingPeriod, SectorMap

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
    """Retained sector map plus recently delisted official lifecycle names.

    Sector seed upserts never delete old rows. The lifecycle union additionally
    keeps a recently delisted name in historical backtests even on a fresh DB;
    live resolution removes it by date/bar freshness.
    """
    mapped = [
        document.symbol
        for document in await SectorMap.find_all().to_list()
        if document.sector not in BLACKLIST_SECTORS
    ]
    cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(
        days=366 * (settings.backtest_years + 1)
    )
    lifecycle = await ListingPeriod.find_all().to_list()
    recent_delisted = [
        row.symbol
        for row in lifecycle
        if row.delisted_at is not None
        and row.delisted_at.replace(tzinfo=None) >= cutoff
    ]
    return sorted(set(mapped + recent_delisted))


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
    """Latest available bank ratios per symbol, fail-closed on unknown PIT dates."""
    rows = await BankRatio.find_all().to_list()
    best: dict[str, BankRatio] = {}
    for r in rows:
        if at is not None:
            if r.available_at is None:
                continue
            if r.available_at.replace(tzinfo=None) > at.replace(tzinfo=None):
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


async def upsert_listing_period(row: dict) -> None:
    await ListingPeriod.find_one(ListingPeriod.symbol == row["symbol"]).upsert(
        {"$set": {key: value for key, value in row.items() if key != "symbol"}},
        on_insert=ListingPeriod(**row),
    )


async def listing_periods_map() -> dict[str, dict]:
    rows = await ListingPeriod.find_all().to_list()
    return {
        row.symbol: {"listed_at": row.listed_at, "delisted_at": row.delisted_at}
        for row in rows
    }


async def listing_coverage(candidates: list[str]) -> dict:
    periods = await listing_periods_map()
    covered = sum(symbol in periods for symbol in candidates)
    return {
        "source": "borsa_istanbul_official",
        "candidates": len(candidates),
        "covered": covered,
        "coverage": covered / len(candidates) if candidates else 0.0,
        "min_universe_size": settings.backtest_min_universe_size,
        "survivorship_safe": (
            len(candidates) >= settings.backtest_min_universe_size
            and covered == len(candidates)
        ),
        # Official files solve listing/delisting survivorship. Historical sector
        # reclassifications are not available in the current source, so synthetic
        # sector-index evidence must remain fail-closed rather than imply full PIT.
        "sector_history_source": "current_static_sector_seed",
        "sector_history_safe": False,
    }
