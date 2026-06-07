from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

import pandas as pd
from pymongo import UpdateOne

from app.domain.types import ScoredSymbol
from app.modules.signals.models import Signal


def _to_doc(ss: ScoredSymbol, at: datetime, strategy_id: str, mode: str) -> dict:
    return {
        "date": at,
        "symbol": ss.symbol,
        "strategy_id": strategy_id,
        "mode": mode,
        "run_id": None,
        "scores": {k: round(float(v), 2) for k, v in ss.scores.items()},
        "combined_score": ss.combined_score,
        "label": ss.label or "AVOID",
        "veto_reasons": ss.veto_reasons,
        "features": {k: round(float(v), 4) for k, v in ss.features.items() if v is not None and v == v},
        "regime": ss.regime,
        "last_price": ss.last_price,
        "return_1d": ss.return_1d,
        "return_5d": ss.return_5d,
        "return_1m": ss.return_1m,
        "stop_loss": ss.stop_loss,
        "take_profit": ss.take_profit,
        "suggested_position_pct": ss.suggested_position_pct,
        "sector": ss.sector,
        "health": ss.health,
    }


async def write_signals(
    scored: list[ScoredSymbol], at: datetime, strategy_id: str = "momentum_breakout", mode: str = "live"
) -> int:
    col = Signal.get_pymongo_collection()
    ops = []
    for ss in scored:
        doc = _to_doc(ss, at, strategy_id, mode)
        ops.append(
            UpdateOne(
                {"strategy_id": strategy_id, "mode": mode, "date": at, "symbol": ss.symbol},
                {"$set": doc},
                upsert=True,
            )
        )
    if ops:
        await col.bulk_write(ops, ordered=False)
    return len(ops)


async def latest_date(strategy_id: str = "momentum_breakout", mode: str = "live") -> datetime | None:
    col = Signal.get_pymongo_collection()
    doc = await col.find_one({"strategy_id": strategy_id, "mode": mode}, sort=[("date", -1)])
    return doc["date"] if doc else None


def year_months(dates: Iterable[object]) -> list[str]:
    """Distinct calendar months (``YYYY-MM``) covered by ``dates``, ascending.

    Pure so the month picker's option list has a unit-testable core; the DB
    wrapper just feeds it the distinct snapshot timestamps.
    """
    return sorted({pd.Timestamp(d).strftime("%Y-%m") for d in dates})


async def available_months(
    strategy_id: str = "momentum_breakout", mode: str = "live"
) -> list[str]:
    """Months that actually have a stored snapshot — the only months the
    monthly-strategy picker should offer (every other month would 404)."""
    col = Signal.get_pymongo_collection()
    dates = await col.distinct("date", {"strategy_id": strategy_id, "mode": mode})
    return year_months(dates)


async def signal_dates_between(
    start: datetime, end: datetime, strategy_id: str = "momentum_breakout", mode: str = "live"
) -> list[datetime]:
    """Distinct snapshot dates in [start, end) for a strategy/mode, ascending."""
    col = Signal.get_pymongo_collection()
    dates = await col.distinct(
        "date",
        {"strategy_id": strategy_id, "mode": mode, "date": {"$gte": start, "$lt": end}},
    )
    return sorted(pd.Timestamp(d).to_pydatetime() for d in dates)


async def latest_signal_for_symbol(symbol: str) -> dict | None:
    """Most recent signal document for a symbol (any strategy/mode), `_id` stripped."""
    doc = await Signal.get_pymongo_collection().find_one(
        {"symbol": symbol}, sort=[("date", -1)]
    )
    if doc:
        doc.pop("_id", None)
    return doc


async def signals_for_date(
    at: datetime, strategy_id: str = "momentum_breakout", mode: str = "live"
) -> list[dict]:
    col = Signal.get_pymongo_collection()
    cur = col.find({"strategy_id": strategy_id, "mode": mode, "date": at}).sort(
        [("combined_score", -1), ("symbol", 1)]  # secondary key → deterministic tie order
    )
    rows = await cur.to_list(length=None)
    for r in rows:
        r.pop("_id", None)
        if isinstance(r.get("date"), datetime):
            r["date"] = pd.Timestamp(r["date"]).strftime("%Y-%m-%d")
    return rows
