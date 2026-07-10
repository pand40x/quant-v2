from __future__ import annotations

from datetime import datetime

from pymongo import UpdateOne

from app.modules.fundamentals.models import AnalystData, Fundamentals

_FIELDS = [
    "net_income", "total_revenue", "gross_profit", "total_assets",
    "current_assets", "current_liabilities", "total_liabilities",
    "long_term_debt", "shares", "operating_cash_flow",
]


def _as_dict(f: Fundamentals) -> dict:
    return {k: getattr(f, k) for k in _FIELDS}


async def upsert_fundamentals(rows: list[dict]) -> int:
    """Persist annual rows while keeping Mongo details inside the repository boundary."""
    if not rows:
        return 0
    collection = Fundamentals.get_pymongo_collection()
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


async def upsert_analyst(row: dict) -> bool:
    if not row:
        return False
    collection = AnalystData.get_pymongo_collection()
    await collection.update_one({"symbol": row["symbol"]}, {"$set": row}, upsert=True)
    return True


async def load_fundamentals_view(at: datetime | None = None) -> dict[str, dict]:
    """Per symbol: {'cur': {...}, 'prev': {...}} from the two latest fiscal years
    whose report was public by `at` (release_date <= at)."""
    q = {}
    if at is not None:
        q["release_date"] = {"$lte": at}
    rows = await Fundamentals.find(q).sort("-fiscal_year").to_list()
    by_sym: dict[str, list[Fundamentals]] = {}
    for r in rows:
        by_sym.setdefault(r.symbol, []).append(r)
    view: dict[str, dict] = {}
    for sym, fs in by_sym.items():
        fs.sort(key=lambda x: x.fiscal_year, reverse=True)
        v = {"cur": _as_dict(fs[0])}
        if len(fs) > 1:
            v["prev"] = _as_dict(fs[1])
        view[sym] = v
    return view


async def load_analyst_map(at: datetime | None = None) -> dict[str, dict]:
    """Latest analyst snapshot per symbol that was public by `at` (fetched_at <= at).
    Point-in-time gated like load_dilution_map / load_bank_ratios_map so a backtest
    replay can never read a future analyst revision (look-ahead discipline)."""
    q = {"fetched_at": {"$lte": at}} if at is not None else {}
    rows = await AnalystData.find(q).sort("-fetched_at").to_list()
    out: dict[str, dict] = {}
    for r in rows:  # first occurrence wins → newest <= at, deterministic
        if r.symbol in out:
            continue
        out[r.symbol] = {
            "company_name": r.company_name,
            "short_name": r.short_name,
            "target_mean": r.target_mean,
            "n_analysts": r.n_analysts,
            "rec_key": r.rec_key,
            "last_price": r.last_price,
        }
    return out


async def load_company_name_map() -> dict[str, str]:
    rows = await AnalystData.find_all().to_list()
    return {
        r.symbol: name
        for r in rows
        if (name := (r.company_name or r.short_name))
    }
