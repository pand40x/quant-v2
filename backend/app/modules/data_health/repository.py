"""ALL Mongo reads for data_health. Read-only, cheap, deterministic probes.

Returns pure SourceProbe summaries (counts, distinct symbols, max-date, range and
PIT violation counts) — never raw documents. checks.py interprets these.
job_runs is read defensively via a plain collection handle: if the cron/ops module
and its collection do not exist yet, that signal degrades to UNKNOWN, never crashes.
"""
from __future__ import annotations

from datetime import UTC, datetime

from app.core.config import settings
from app.core.db import get_client
from app.modules.data_health.checks import SourceProbe
from app.modules.data_health.models.registry import REGISTRY, SourceSpec
from app.modules.data_health.models.report import JobRunView
from app.modules.universe.repository import BLACKLIST_SECTORS


def _db():
    return get_client()[settings.mongo_db]


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


async def _max_date(coll: str, field: str) -> datetime | None:
    doc = await _db()[coll].find_one({field: {"$ne": None}}, sort=[(field, -1)])
    return _aware(doc[field]) if doc and doc.get(field) else None


async def _distinct_symbols(coll: str) -> frozenset[str]:
    return frozenset(await _db()[coll].distinct("symbol"))


async def _count(coll: str) -> int:
    return await _db()[coll].count_documents({})


_DATE_FIELD = {
    "prices": "ts",
    "signals": "date",
    "fundamentals": "release_date",
    "isyatirim_financials": "available_at",
    "analyst_data": "fetched_at",
    "foreign_ratio_history": "date",
    "capital_events": "event_date",
    "bank_quarterly_ratios": "available_at",
    "sectors": None,
    "index_membership": "joined_at",
    "listing_periods": "listed_at",
    "backtest_runs": "created_at",
    "calibration_runs": "created_at",
}


async def probe_simple(spec: SourceSpec) -> SourceProbe:
    """count + distinct(symbol) + max(date) for sources without special range checks."""
    coll = spec.collections[0]
    count = await _count(coll)
    if count == 0:
        return SourceProbe(source_id=spec.id, exists=False, count=0)
    date_field = _DATE_FIELD.get(coll)
    has_symbol = coll not in ("backtest_runs", "calibration_runs", "index_membership")
    syms = await _distinct_symbols(coll) if has_symbol else frozenset()
    latest = await _max_date(coll, date_field) if date_field else None
    pit_null = (
        await _db()[coll].count_documents(
            {"$or": [{spec.pit_field: None}, {spec.pit_field: {"$exists": False}}]}
        )
        if spec.pit_field
        else 0
    )
    return SourceProbe(
        source_id=spec.id, exists=True, count=count,
        present_symbols=syms, latest_date=latest, pit_null=pit_null,
    )


async def probe_prices() -> SourceProbe:
    coll = "prices"
    count = await _count(coll)
    if count == 0:
        return SourceProbe(source_id="prices", exists=False, count=0)
    syms = await _distinct_symbols(coll)
    latest = await _max_date(coll, "ts")
    now = datetime.now(UTC)
    # Range violations via aggregation $match-count (no full client scan).
    bad = await _db()[coll].count_documents({
        "$or": [
            {"close": {"$lte": 0}}, {"open": {"$lte": 0}},
            {"high": {"$lte": 0}}, {"low": {"$lte": 0}}, {"adj_close": {"$lte": 0}},
            {"volume": {"$lt": 0}},
            {"$expr": {"$lt": ["$high", "$low"]}},
            {"$expr": {"$lt": ["$high", "$close"]}},
            {"$expr": {"$gt": ["$low", "$close"]}},
            {"ts": {"$gt": now}},
        ]
    })
    disc = await count_price_discontinuities()
    return SourceProbe(
        source_id="prices", exists=True, count=count, present_symbols=syms,
        latest_date=latest, range_violations=bad, range_checked=count,
        extra={"discontinuities": disc},
    )


async def count_price_discontinuities(lo: float = 0.5, hi: float = 2.0) -> int:
    """Remaining unadjusted corporate-action artifacts: single-day adj_close ratio
    outside [lo, hi] (BIST-impossible). Should be 0 after `repair-prices`."""
    pipeline = [
        {"$sort": {"symbol": 1, "ts": 1}},
        {"$setWindowFields": {
            "partitionBy": "$symbol", "sortBy": {"ts": 1},
            "output": {"prev": {"$shift": {"output": "$adj_close", "by": -1}}},
        }},
        {"$match": {"prev": {"$gt": 0}, "$expr": {"$or": [
            {"$lt": [{"$divide": ["$adj_close", "$prev"]}, lo]},
            {"$gt": [{"$divide": ["$adj_close", "$prev"]}, hi]},
        ]}}},
        {"$count": "n"},
    ]
    cursor = await _db()["prices"].aggregate(pipeline)
    res = await cursor.to_list(1)
    return res[0]["n"] if res else 0


async def probe_financials(spec: SourceSpec) -> SourceProbe:
    """fundamentals / isyatirim_financials: PIT null + future/inverted + range."""
    coll = spec.collections[0]
    count = await _count(coll)
    if count == 0:
        return SourceProbe(source_id=spec.id, exists=False, count=0)
    syms = await _distinct_symbols(coll)
    pit = spec.pit_field
    latest = await _max_date(coll, pit)
    now = datetime.now(UTC)
    pit_null = await _db()[coll].count_documents({pit: None})
    # available_at/release_date in the future OR period_end after the PIT stamp.
    pit_bad = await _db()[coll].count_documents({
        "$or": [
            {pit: {"$gt": now}},
            {"$expr": {"$gt": ["$period_end", f"${pit}"]}},
        ]
    })
    # Range: total_assets must be > 0 (negative/zero impossible) — sample over all.
    bad = await _db()[coll].count_documents({"total_assets": {"$lte": 0}})
    return SourceProbe(
        source_id=spec.id, exists=True, count=count, present_symbols=syms,
        latest_date=latest, pit_null=pit_null, pit_future_or_inverted=pit_bad,
        range_violations=bad, range_checked=count,
    )


async def probe_foreign() -> SourceProbe:
    coll = "foreign_ratio_history"
    count = await _count(coll)
    if count == 0:
        return SourceProbe(source_id="foreign", exists=False, count=0)
    syms = await _distinct_symbols(coll)
    latest = await _max_date(coll, "date")
    # foreign_ratio in [0,100]; chg_1w/1m in [-100,100]. nulls are not violations.
    bad = await _db()[coll].count_documents({
        "$or": [
            {"foreign_ratio": {"$lt": 0}}, {"foreign_ratio": {"$gt": 100}},
            {"chg_1w": {"$lt": -100}}, {"chg_1w": {"$gt": 100}},
            {"chg_1m": {"$lt": -100}}, {"chg_1m": {"$gt": 100}},
        ]
    })
    return SourceProbe(
        source_id="foreign", exists=True, count=count, present_symbols=syms,
        latest_date=latest, range_violations=bad, range_checked=count,
    )


async def probe_capital_events() -> SourceProbe:
    coll = "capital_events"
    count = await _count(coll)
    if count == 0:
        return SourceProbe(source_id="capital_events", exists=False, count=0)
    syms = await _distinct_symbols(coll)
    latest = await _max_date(coll, "event_date")
    pit_null = await _db()[coll].count_documents({"event_date": None})
    bad = await _db()[coll].count_documents(capital_event_range_violation_query())
    return SourceProbe(
        source_id="capital_events", exists=True, count=count, present_symbols=syms,
        latest_date=latest, pit_null=pit_null, range_violations=bad, range_checked=count,
    )


def capital_event_range_violation_query() -> dict:
    """Capital event ratios/amounts are non-negative.

    İş Yatırım can legitimately report very large positive bonus/cash figures
    (high nominal dividend or large bonus issue). Treating >1000 as a parse error
    made valid events fail Data Health; negative values are the impossible case.
    """
    return {
        "$or": [
            {"rights_ratio": {"$lt": 0}},
            {"bonus_ratio": {"$lt": 0}},
            {"cash_dividend_ratio": {"$lt": 0}},
        ]
    }


async def probe_bank_ratios() -> SourceProbe:
    coll = "bank_quarterly_ratios"
    count = await _count(coll)
    if count == 0:
        return SourceProbe(source_id="bank_ratios", exists=False, count=0)
    syms = await _distinct_symbols(coll)
    latest = await _max_date(coll, "available_at")
    now = datetime.now(UTC)
    pit_null = await _db()[coll].count_documents({"available_at": None})
    pit_bad = await _db()[coll].count_documents(bank_ratio_pit_violation_query(now))
    # fraction bounds: car (0,1), npl [0,1), roe (-1,2), roa (-0.2,0.2),
    # nim (0,1). cost_to_income can exceed 1 for weak/loss-making banks; flag
    # only absurd parses.
    bad = await _db()[coll].count_documents({
        "$or": [
            {"car_ratio": {"$lte": 0}}, {"car_ratio": {"$gte": 1}},
            {"npl_ratio": {"$lt": 0}}, {"npl_ratio": {"$gte": 1}},
            {"roe": {"$lte": -1}}, {"roe": {"$gte": 2}},
            {"roa": {"$lte": -0.2}}, {"roa": {"$gte": 0.2}},
            {"nim": {"$lte": 0}}, {"nim": {"$gte": 1}},
            {"cost_to_income": {"$lte": 0}}, {"cost_to_income": {"$gte": 5}},
        ]
    })
    return SourceProbe(
        source_id="bank_ratios", exists=True, count=count, present_symbols=syms,
        latest_date=latest, pit_null=pit_null, pit_future_or_inverted=pit_bad,
        range_violations=bad, range_checked=count,
    )


def bank_ratio_pit_violation_query(now: datetime) -> dict:
    return {
        "$or": [
            {"available_at": {"$gt": now}},
            {"$expr": {"$gt": ["$period_end", "$available_at"]}},
        ]
    }


async def probe_analyst(spec: SourceSpec) -> SourceProbe:
    coll = "analyst_data"
    count = await _count(coll)
    if count == 0:
        return SourceProbe(source_id="analyst", exists=False, count=0)
    syms = await _distinct_symbols(coll)
    latest = await _max_date(coll, "fetched_at")
    # target_mean/last_price > 0; upside in (-0.9, 5.0). null target_mean not a viol.
    bad = await _db()[coll].count_documents({
        "$or": [
            {"target_mean": {"$lte": 0}}, {"last_price": {"$lte": 0}},
            {"upside": {"$lte": -0.9}}, {"upside": {"$gte": 5.0}},
        ]
    })
    return SourceProbe(
        source_id="analyst", exists=True, count=count, present_symbols=syms,
        latest_date=latest, range_violations=bad, range_checked=count,
    )


async def cross_val_financials() -> dict:
    """İşY vs yfinance: median rel-diff of total_assets & net_income over the last
    common fiscal year, common symbols. Pure-numeric summary (no raw docs out)."""
    isy = _db()["isyatirim_financials"]
    fund = _db()["fundamentals"]
    fields = ("total_assets", "net_income")

    # Latest year per symbol on each side.
    async def _latest_by_symbol(coll) -> dict[str, dict]:
        out: dict[str, dict] = {}
        async for d in coll.find({}, sort=[("fiscal_year", -1)]):
            sym = d.get("symbol")
            if sym and sym not in out:
                out[sym] = d
        return out

    isy_map = await _latest_by_symbol(isy)
    fund_map = await _latest_by_symbol(fund)
    common = sorted(set(isy_map) & set(fund_map))
    rel: dict[str, list[float]] = {f: [] for f in fields}
    eps = 1.0
    for sym in common:
        a, b = isy_map[sym], fund_map[sym]
        for f in fields:
            av, bv = a.get(f), b.get(f)
            if av is None or bv is None:
                continue
            rel[f].append(abs(av - bv) / max(abs(bv), eps))

    def _median(xs: list[float]) -> float | None:
        if not xs:
            return None
        xs = sorted(xs)
        m = len(xs) // 2
        return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2

    return {
        "total_assets": _median(rel["total_assets"]),
        "net_income": _median(rel["net_income"]),
        "n_common": len(common),
    }


async def factor_coverage_summary() -> dict:
    """Per-algo None/total over the latest signals date — from signals.scores.
    None ≡ algo did not score the symbol (key absent or null)."""
    col = _db()["signals"]
    head = await col.find_one({"mode": "live"}, sort=[("date", -1)])
    if not head:
        return {}
    at = head["date"]
    summary: dict[str, dict[str, int]] = {}
    async for d in col.find({"mode": "live", "date": at}, {"scores": 1, "_id": 0}):
        scores = d.get("scores") or {}
        from app.modules.strategy.builtin import MOMENTUM_BREAKOUT
        algos = MOMENTUM_BREAKOUT.scoring_algos + MOMENTUM_BREAKOUT.observability_algos
        for algo in algos:
            s = summary.setdefault(algo, {"none": 0, "total": 0})
            s["total"] += 1
            if scores.get(algo) is None:
                s["none"] += 1
    return summary


async def scoring_universe_symbols() -> frozenset[str]:
    """All sector-mapped symbols minus blacklist (mirror universe.seed)."""
    syms = [
        d["symbol"]
        for d in await _db()["sectors"].find({}, {"symbol": 1, "sector": 1, "_id": 0}).to_list(None)
        if d.get("sector") not in BLACKLIST_SECTORS
    ]
    return frozenset(syms)


async def sector_map() -> dict[str, str]:
    rows = await _db()["sectors"].find({}, {"symbol": 1, "sector": 1, "_id": 0}).to_list(None)
    return {r["symbol"]: r["sector"] for r in rows if r.get("symbol")}


async def price_extra_symbols() -> frozenset[str]:
    """XU100 + USDTRY + every SYNTH_* present in the price collection (coverage denom)."""
    syms = await _distinct_symbols("prices")
    return frozenset(s for s in syms if s in ("XU100", "USDTRY") or s.startswith("SYNTH_"))


async def latest_job_runs() -> dict[str, JobRunView]:
    """Latest run per job from `job_runs`. DEFENSIVE: if the collection/module is
    absent (cron is a sibling task), returns {} so every job_run check is UNKNOWN."""
    try:
        names = await _db().list_collection_names()
        if "job_runs" not in names:
            return {}
        out: dict[str, JobRunView] = {}
        async for d in _db()["job_runs"].find({}, sort=[("started_at", -1)]):
            job = d.get("job")
            if not job or job in out:
                continue

            def _iso(v):
                return v.isoformat() if isinstance(v, datetime) else (v or None)

            out[job] = JobRunView(
                job=job,
                started_at=_iso(d.get("started_at")),
                finished_at=_iso(d.get("finished_at")),
                status=str(d.get("status") or "unknown"),
                rows=d.get("rows"),
                error=d.get("error"),
            )
        return out
    except Exception:  # noqa: BLE001 — never let an ops/job_runs hiccup crash the report
        return {}


_SPECIAL = {
    "prices": probe_prices,
    "fundamentals": lambda s=None: probe_financials(_spec("fundamentals")),
    "isy_financials": lambda s=None: probe_financials(_spec("isy_financials")),
    "foreign": probe_foreign,
    "capital_events": probe_capital_events,
    "bank_ratios": probe_bank_ratios,
    "analyst": lambda s=None: probe_analyst(_spec("analyst")),
}


def _spec(source_id: str) -> SourceSpec:
    return next(s for s in REGISTRY if s.id == source_id)


async def probe_all() -> tuple[list[SourceProbe], dict, dict[str, JobRunView]]:
    """Probe every registry source + cross-val + job_runs, all read-only."""
    probes: list[SourceProbe] = []
    for spec in REGISTRY:
        fn = _SPECIAL.get(spec.id)
        probes.append(await fn() if fn else await probe_simple(spec))
    cross = await cross_val_financials()
    jobs = await latest_job_runs()
    return probes, cross, jobs
