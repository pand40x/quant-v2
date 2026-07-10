from __future__ import annotations

from datetime import datetime, timedelta

from pymongo import UpdateOne

from app.modules.isyatirim.models import CapitalEvent, ForeignRatioSnapshot, IsyFinancials

_FIN_FIELDS = [
    "net_income", "total_revenue", "gross_profit", "total_assets", "current_assets",
    "current_liabilities", "total_liabilities", "long_term_debt", "operating_cash_flow", "equity",
]


async def upsert_foreign_snapshots(rows: list[dict]) -> int:
    if not rows:
        return 0
    collection = ForeignRatioSnapshot.get_pymongo_collection()
    await collection.bulk_write(
        [
            UpdateOne(
                {"symbol": row["symbol"], "date": row["date"]},
                {"$set": row},
                upsert=True,
            )
            for row in rows
        ],
        ordered=False,
    )
    return len(rows)


async def backfill_latest_foreign_snapshot() -> tuple[datetime | None, int]:
    """Reconstruct one-week/month history without exposing Mongo operations to ingest."""
    collection = ForeignRatioSnapshot.get_pymongo_collection()
    latest = await collection.find_one({}, sort=[("date", -1)])
    if not latest:
        return None, 0

    base = latest["date"]
    rows = await collection.find({"date": base}).to_list(length=None)
    dates = ((base - timedelta(days=7), "chg_1w"), (base - timedelta(days=30), "chg_1m"))
    operations = []
    for row in rows:
        foreign_ratio = row.get("foreign_ratio")
        if foreign_ratio is None:
            continue
        for target_date, change_key in dates:
            change = row.get(change_key)
            if change is None:
                continue
            reconstructed = {
                "symbol": row["symbol"],
                "date": target_date,
                "foreign_ratio": round(foreign_ratio - change, 4),
                "chg_1w": None,
                "chg_1m": None,
            }
            operations.append(
                UpdateOne(
                    {"symbol": row["symbol"], "date": target_date},
                    {"$setOnInsert": reconstructed},
                    upsert=True,
                )
            )
    if operations:
        await collection.bulk_write(operations, ordered=False)
    return base, len(operations)


async def upsert_capital_events(rows: list[dict]) -> int:
    if not rows:
        return 0
    collection = CapitalEvent.get_pymongo_collection()
    await collection.bulk_write(
        [
            UpdateOne(
                {
                    "symbol": row["symbol"],
                    "event_date": row["event_date"],
                    "kind": row["kind"],
                },
                {"$set": row},
                upsert=True,
            )
            for row in rows
        ],
        ordered=False,
    )
    return len(rows)


async def upsert_isy_financials(rows: list[dict]) -> int:
    if not rows:
        return 0
    collection = IsyFinancials.get_pymongo_collection()
    await collection.bulk_write(
        [
            UpdateOne(
                {"symbol": row["symbol"], "fiscal_year": row["fiscal_year"]},
                {"$set": row},
                upsert=True,
            )
            for row in rows
        ],
        ordered=False,
    )
    return len(rows)


async def load_foreign_map(at: datetime | None = None) -> dict[str, dict]:
    """Latest foreign-ratio snapshot per symbol (<= at if given)."""
    q = {"date": {"$lte": at}} if at else {}
    rows = await ForeignRatioSnapshot.find(q).sort("-date").to_list()
    out: dict[str, dict] = {}
    for r in rows:
        if r.symbol not in out:  # first = latest due to sort
            out[r.symbol] = {"foreign_ratio": r.foreign_ratio, "chg_1w": r.chg_1w, "chg_1m": r.chg_1m}
    return out


async def load_dilution_map(at: datetime) -> dict[str, dict]:
    """Per symbol: most recent rights (bedelli) event on/before `at`."""
    rows = await CapitalEvent.find(
        {"event_date": {"$lte": at}, "kind": {"$in": ["bedelli", "bedelli_bedelsiz"]}}
    ).sort("-event_date", "+kind").to_list()  # +kind → deterministic same-date tie-break
    at_naive = at.replace(tzinfo=None)
    out: dict[str, dict] = {}
    for r in rows:
        if r.symbol not in out:
            ed = r.event_date.replace(tzinfo=None)
            months = (at_naive - ed).days / 30.44
            out[r.symbol] = {"months_since_rights": months, "rights_ratio": r.rights_ratio}
    return out


async def load_isy_financials_view(at: datetime | None = None) -> dict[str, dict]:
    """Per symbol: {'cur':{...}, 'prev':{...}} from the two latest fiscal years public by `at`."""
    q = {"available_at": {"$lte": at}} if at else {}
    rows = await IsyFinancials.find(q).sort("-fiscal_year").to_list()
    by_sym: dict[str, list[IsyFinancials]] = {}
    for r in rows:
        by_sym.setdefault(r.symbol, []).append(r)
    view: dict[str, dict] = {}
    for sym, fs in by_sym.items():
        fs.sort(key=lambda x: x.fiscal_year, reverse=True)
        v = {"cur": {f: getattr(fs[0], f) for f in _FIN_FIELDS}}
        if len(fs) > 1:
            v["prev"] = {f: getattr(fs[1], f) for f in _FIN_FIELDS}
        view[sym] = v
    return view
