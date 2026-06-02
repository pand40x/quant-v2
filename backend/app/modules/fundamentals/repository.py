from __future__ import annotations

from datetime import datetime

from app.modules.fundamentals.models import AnalystData, Fundamentals

_FIELDS = [
    "net_income", "total_revenue", "gross_profit", "total_assets",
    "current_assets", "current_liabilities", "total_liabilities",
    "long_term_debt", "shares", "operating_cash_flow",
]


def _as_dict(f: Fundamentals) -> dict:
    return {k: getattr(f, k) for k in _FIELDS}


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


async def load_analyst_map() -> dict[str, dict]:
    rows = await AnalystData.find_all().to_list()
    return {
        r.symbol: {
            "company_name": r.company_name,
            "short_name": r.short_name,
            "target_mean": r.target_mean,
            "n_analysts": r.n_analysts,
            "rec_key": r.rec_key,
            "last_price": r.last_price,
        }
        for r in rows
    }


async def load_company_name_map() -> dict[str, str]:
    rows = await AnalystData.find_all().to_list()
    return {
        r.symbol: name
        for r in rows
        if (name := (r.company_name or r.short_name))
    }
