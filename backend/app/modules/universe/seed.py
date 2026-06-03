"""Load the static universe seeds (sectors, membership, bank ratios) into Mongo."""
from __future__ import annotations

import csv
import re
from calendar import monthrange
from datetime import UTC, datetime, timedelta

from app.core.config import SEED_DIR
from app.modules.universe.models import BankRatio, IndexMembership, SectorMap

# Sectors removed from the scoring universe (systematically negative). Banks stay IN.
BLACKLIST_SECTORS = {"Tekstil", "Teknoloji", "Çimento", "İlaç / Sağlık"}
BANK_RATIO_SEED_DISCLOSURE_DAYS = 45


def bank_ratio_seed_dates(period: str) -> tuple[datetime, datetime]:
    """Conservative PIT stamp for curated bank-ratio seed rows.

    Seed rows are hand-curated from public IR reports. They still need a usable
    `available_at` so Data Health and historical loading do not treat them as
    unstamped current data. Official TBB workbook ingestion uses its own more
    conservative lag; these seed rows come from public bank IR material.
    """
    m = re.fullmatch(r"(\d{4})Q([1-4])", period.strip())
    if not m:
        raise ValueError(f"bank ratio seed period must be YYYYQn, got {period!r}")
    year, quarter = int(m.group(1)), int(m.group(2))
    month = quarter * 3
    period_end = datetime(year, month, monthrange(year, month)[1], tzinfo=UTC)
    return period_end, period_end + timedelta(days=BANK_RATIO_SEED_DISCLOSURE_DAYS)


async def load_seeds() -> dict[str, int]:
    counts = {"sectors": 0, "membership": 0, "bank_ratios": 0}

    with open(SEED_DIR / "sectors.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            sym = row["symbol"].strip()
            if not sym:
                continue
            await SectorMap.find_one(SectorMap.symbol == sym).upsert(
                {"$set": {"sector": row["sector"].strip(), "subsector": row.get("subsector", "").strip()}},
                on_insert=SectorMap(symbol=sym, sector=row["sector"].strip(), subsector=row.get("subsector", "").strip()),
            )
            counts["sectors"] += 1

    with open(SEED_DIR / "bist100_membership.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            sym = row["symbol"].strip()
            if not sym:
                continue
            joined = datetime.fromisoformat(row["joined_at"]).replace(tzinfo=UTC)
            left = (
                datetime.fromisoformat(row["left_at"]).replace(tzinfo=UTC)
                if row.get("left_at")
                else None
            )
            await IndexMembership.find_one(
                IndexMembership.symbol == sym, IndexMembership.joined_at == joined
            ).upsert(
                {"$set": {"left_at": left, "confidence": row.get("confidence", "medium")}},
                on_insert=IndexMembership(
                    symbol=sym, joined_at=joined, left_at=left,
                    confidence=row.get("confidence", "medium"), source=row.get("source", "seed"),
                ),
            )
            counts["membership"] += 1

    with open(SEED_DIR / "bank_ratios.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            sym = row["symbol"].strip()
            if not sym:
                continue
            def _f(k, _row=row):
                v = _row.get(k, "").strip()
                return float(v) if v else None
            period_end, available_at = bank_ratio_seed_dates(row["period"])
            await BankRatio.find_one(
                BankRatio.symbol == sym, BankRatio.period == row["period"]
            ).upsert(
                {"$set": {"npl_ratio": _f("npl_ratio"), "car_ratio": _f("car_ratio"),
                          "nim": _f("nim"), "cost_to_income": _f("cost_to_income"),
                          "period_end": period_end, "available_at": available_at,
                          "source": row.get("source", "seed") or "seed"}},
                on_insert=BankRatio(
                    symbol=sym, period=row["period"], npl_ratio=_f("npl_ratio"),
                    car_ratio=_f("car_ratio"), nim=_f("nim"), cost_to_income=_f("cost_to_income"),
                    period_end=period_end, available_at=available_at,
                    source=row.get("source", "seed") or "seed",
                ),
            )
            counts["bank_ratios"] += 1

    return counts


async def scoring_universe() -> list[str]:
    """Symbols eligible for scoring: all sector-mapped symbols minus blacklist."""
    syms = [
        d.symbol
        for d in await SectorMap.find_all().to_list()
        if d.sector not in BLACKLIST_SECTORS
    ]
    return sorted(set(syms))


async def all_seed_symbols() -> list[str]:
    return sorted({d.symbol for d in await SectorMap.find_all().to_list()})
