"""HTTP surface. Reads persisted signals + backtest runs and shapes JSON for the UI."""
from __future__ import annotations

import asyncio
from datetime import datetime

import pandas as pd
from fastapi import APIRouter, HTTPException

from app.core.config import settings
from app.modules.backtest.diagnostics import build_diagnostics_payload, build_underperform_research
from app.modules.backtest.experiments import run_broad_underperformance_search, run_underperformance_experiments
from app.modules.backtest.repository import latest_calibration, latest_run
from app.modules.fundamentals.repository import load_company_name_map
from app.modules.market_data.repository import BENCHMARK, FX, load_series
from app.modules.market_data.yfinance_source import fetch_quote
from app.modules.pipeline.engine import load_full_panel
from app.modules.signals.models import Signal
from app.modules.signals.repository import latest_date, signals_for_date
from app.modules.strategy.risk_adjustments import inverse_vol_weights
from app.modules.strategy.builtin import MOMENTUM_BREAKOUT

router = APIRouter(prefix="/api")

_BUYABLE = {"STRONG_BUY", "BUY"}


async def _latest_signals() -> tuple[str | None, list[dict]]:
    d = await latest_date()
    if d is None:
        return None, []
    rows = await signals_for_date(d)
    return pd.Timestamp(d).strftime("%Y-%m-%d"), rows


def _with_company_names(rows: list[dict], names: dict[str, str]) -> list[dict]:
    if not names:
        return rows
    out = []
    for row in rows:
        sym = row.get("symbol")
        if sym in names and not row.get("company_name"):
            row = {**row, "company_name": names[sym]}
        out.append(row)
    return out


def _select_picks(rows: list[dict], top_n: int, cap: int) -> list[dict]:
    buyable = [r for r in rows if r.get("label") in _BUYABLE and r.get("combined_score") is not None]
    buyable.sort(key=lambda r: (-r["combined_score"], r["symbol"]))
    picks, per_sector = [], {}
    for r in buyable:
        sec = r.get("sector") or "?"
        if per_sector.get(sec, 0) >= cap:
            continue
        picks.append(r)
        per_sector[sec] = per_sector.get(sec, 0) + 1
        if len(picks) >= top_n:
            break
    return picks


@router.get("/picks")
async def picks():
    date, rows = await _latest_signals()
    rows = _with_company_names(rows, await load_company_name_map())
    picks = _select_picks(rows, settings.recommendation_top_n, settings.backtest_sector_cap)
    # Basket weighting: inverse-vol (trims single-name dispersion drag) or equal.
    if settings.position_sizing == "inverse_vol":
        weights = inverse_vol_weights([p.get("features", {}).get("realized_vol_120d") for p in picks])
    else:
        weights = [1.0 / len(picks)] * len(picks) if picks else []
    for p, w in zip(picks, weights):
        p["portfolio_weight"] = round(float(w), 4)
    regime = rows[0]["regime"] if rows else None
    return {"date": date, "regime": regime, "top_n": settings.recommendation_top_n,
            "position_sizing": settings.position_sizing, "picks": picks}


@router.get("/scanner")
async def scanner():
    date, rows = await _latest_signals()
    rows = _with_company_names(rows, await load_company_name_map())
    dist: dict[str, int] = {}
    for r in rows:
        dist[r["label"]] = dist.get(r["label"], 0) + 1
    regime = rows[0]["regime"] if rows else None
    return {"date": date, "regime": regime, "count": len(rows), "label_distribution": dist, "signals": rows}


@router.get("/sectors")
async def sectors():
    _, rows = await _latest_signals()
    agg: dict[str, dict] = {}
    for r in rows:
        sec = r.get("sector") or "?"
        a = agg.setdefault(sec, {"sector": sec, "count": 0, "buy": 0, "avg_score": 0.0, "_sum": 0.0})
        a["count"] += 1
        if r.get("label") in _BUYABLE:
            a["buy"] += 1
        if r.get("combined_score") is not None:
            a["_sum"] += r["combined_score"]
    out = []
    for a in agg.values():
        a["avg_score"] = round(a["_sum"] / a["count"], 1) if a["count"] else 0.0
        a.pop("_sum")
        out.append(a)
    out.sort(key=lambda x: -x["avg_score"])
    return {"sectors": out}


@router.get("/stocks/{symbol}/history")
async def stock_history(symbol: str):
    symbol = symbol.upper()
    df = await load_series(symbol)
    if df.empty:
        raise HTTPException(404, f"no price history for {symbol}")
    df = df.tail(400)
    history = [
        {"date": pd.Timestamp(ts).strftime("%Y-%m-%d"), "close": round(float(r["close"]), 2),
         "volume": float(r["volume"])}
        for ts, r in df.iterrows()
    ]
    sig = await Signal.find_one(Signal.symbol == symbol, sort=[("date", -1)])
    signal = None
    if sig:
        signal = sig.model_dump(exclude={"id"})
        signal["date"] = pd.Timestamp(signal["date"]).strftime("%Y-%m-%d")
    return {"symbol": symbol, "history": history, "signal": signal}


@router.get("/stocks/{symbol}/quote")
async def stock_quote(symbol: str):
    """Live(ish) price for one symbol — intraday last when available, else last
    daily close, plus change vs previous close. yfinance call off the event loop."""
    q = await asyncio.to_thread(fetch_quote, symbol.upper())
    if q is None:
        raise HTTPException(404, f"no quote for {symbol}")
    return q


@router.get("/quotes")
async def quotes(symbols: str):
    """Batch quotes (max 20) for the symbols in a comma-separated list."""
    syms = [s.strip().upper() for s in symbols.split(",") if s.strip()][:20]
    results = await asyncio.gather(*(asyncio.to_thread(fetch_quote, s) for s in syms))
    return {"quotes": [q for q in results if q is not None]}


@router.get("/algorithms")
async def algorithms():
    cfg = MOMENTUM_BREAKOUT
    items = [
        {"id": aid, "weight": cfg.weights[aid], "role": "scoring"}
        for aid in cfg.scoring_algos
    ]
    items += [{"id": aid, "weight": 0.0, "role": "observability"} for aid in cfg.observability_algos]
    return {"strategy": cfg.id, "combiner": cfg.combiner_policy, "algorithms": items}


@router.get("/backtest/latest")
async def backtest_latest():
    run = await latest_run()
    if run is None:
        raise HTTPException(404, "no backtest run yet")
    d = run.model_dump(exclude={"id"})
    for k in ("created_at", "start", "end"):
        if isinstance(d.get(k), datetime):
            d[k] = pd.Timestamp(d[k]).strftime("%Y-%m-%d")
    return d


@router.get("/backtest/diagnostics/latest")
async def backtest_diagnostics_latest():
    run = await latest_run()
    if run is None:
        raise HTTPException(404, "no backtest run yet")
    benchmark, fx = await asyncio.gather(load_series(BENCHMARK), load_series(FX))
    return build_diagnostics_payload(run.model_dump(exclude={"id"}), benchmark, fx)


@router.get("/backtest/research/latest")
async def backtest_research_latest():
    run = await latest_run()
    if run is None:
        raise HTTPException(404, "no backtest run yet")
    panel, sector_of, candidates = await load_full_panel()
    benchmark, fx = panel.get(BENCHMARK), panel.get(FX)
    diagnostics = build_diagnostics_payload(run.model_dump(exclude={"id"}), benchmark, fx)
    underperform = build_underperform_research(
        diagnostics["monthly"], panel, sector_of, candidates,
        settings.backtest_top_n, settings.backtest_sector_cap, settings.backtest_slippage_bps,
    )
    return {
        "strategy_id": diagnostics["strategy_id"],
        "start": diagnostics["start"],
        "end": diagnostics["end"],
        "summary": diagnostics["summary"],
        "regime_candidate_tests": diagnostics["regime_candidate_tests"],
        "underperform_months": underperform,
    }


@router.get("/backtest/experiments/latest")
async def backtest_experiments_latest():
    return await run_underperformance_experiments()


@router.get("/backtest/experiment-search/latest")
async def backtest_experiment_search_latest():
    return await run_broad_underperformance_search()


@router.get("/calibration/latest")
async def calibration_latest():
    run = await latest_calibration()
    if run is None:
        raise HTTPException(404, "no calibration run yet")
    d = run.model_dump(exclude={"id"})
    if isinstance(d.get("created_at"), datetime):
        d["created_at"] = pd.Timestamp(d["created_at"]).strftime("%Y-%m-%d")
    return d
