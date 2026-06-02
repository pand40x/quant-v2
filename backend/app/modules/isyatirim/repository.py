from __future__ import annotations

from datetime import datetime

from app.modules.isyatirim.models import CapitalEvent, ForeignRatioSnapshot, IsyFinancials

_FIN_FIELDS = [
    "net_income", "total_revenue", "gross_profit", "total_assets", "current_assets",
    "current_liabilities", "total_liabilities", "long_term_debt", "operating_cash_flow", "equity",
]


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
