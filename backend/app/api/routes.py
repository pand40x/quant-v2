"""HTTP surface. Reads persisted signals + backtest runs and shapes JSON for the UI."""
from __future__ import annotations

import asyncio
from datetime import datetime

import pandas as pd
from fastapi import APIRouter, HTTPException, Path, Query
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.modules.backtest.benchmark_set import build_benchmark_set
from app.modules.backtest.diagnostics import build_diagnostics_payload, build_underperform_research
from app.modules.backtest.experiments import (
    run_broad_underperformance_search,
    run_underperformance_experiments,
)
from app.modules.backtest.horizon import run_horizon_backtests
from app.modules.backtest.repository import (
    latest_calibration,
    latest_research_run,
    latest_run,
    latest_weight_ab,
)
from app.modules.fundamentals.repository import load_company_name_map
from app.modules.market_data.repository import BENCHMARK, FX, load_panel, load_series
from app.modules.market_data.yfinance_source import fetch_quote
from app.modules.pipeline.engine import load_full_panel
from app.modules.signals.repository import (
    latest_date,
    latest_signal_for_symbol,
    signals_for_date,
)
from app.modules.strategy.builtin import MOMENTUM_BREAKOUT
from app.modules.strategy.monthly_service import (
    BUYABLE_LABELS,
    InvalidStrategyMonth,
    MonthlyStrategyNotFound,
    build_monthly_strategy_payload,
    select_signal_picks,
    with_company_names,
)
from app.modules.strategy.risk_adjustments import inverse_vol_weights

router = APIRouter(prefix="/api")

def _no_store_json(content: dict) -> JSONResponse:
    return JSONResponse(
        content=content,
        headers={
            "Cache-Control": "no-store, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


async def _latest_signals() -> tuple[str | None, list[dict]]:
    d = await latest_date()
    if d is None:
        return None, []
    rows = await signals_for_date(d)
    return pd.Timestamp(d).strftime("%Y-%m-%d"), rows


@router.get("/picks")
async def picks():
    date, rows = await _latest_signals()
    rows = with_company_names(rows, await load_company_name_map())
    picks = select_signal_picks(
        rows, settings.recommendation_top_n, settings.backtest_sector_cap
    )
    # Basket weighting: inverse-vol (trims single-name dispersion drag) or equal.
    if settings.position_sizing == "inverse_vol":
        weights = inverse_vol_weights([p.get("features", {}).get("realized_vol_120d") for p in picks])
    else:
        weights = [1.0 / len(picks)] * len(picks) if picks else []
    for p, w in zip(picks, weights, strict=False):
        p["portfolio_weight"] = round(float(w), 4)
    regime = rows[0]["regime"] if rows else None
    return {"date": date, "regime": regime, "top_n": settings.recommendation_top_n,
            "position_sizing": settings.position_sizing, "picks": picks}


@router.get("/strategy/monthly")
async def monthly_strategy(month: str | None = None):
    try:
        payload = await build_monthly_strategy_payload(month)
    except InvalidStrategyMonth as exc:
        raise HTTPException(400, str(exc)) from exc
    except MonthlyStrategyNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    return _no_store_json(payload)


@router.get("/strategy/horizon-backtest")
async def strategy_horizon_backtest(horizon_months: int | None = None):
    if horizon_months is not None and horizon_months <= 0:
        raise HTTPException(400, "horizon_months must be positive")
    horizons = (horizon_months,) if horizon_months is not None else (3, 6)
    return _no_store_json(await run_horizon_backtests(horizons=horizons))


@router.get("/scanner")
async def scanner():
    date, rows = await _latest_signals()
    rows = with_company_names(rows, await load_company_name_map())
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
        if r.get("label") in BUYABLE_LABELS:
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
async def stock_history(symbol: str = Path(..., min_length=1, max_length=12)):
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
    signal = await latest_signal_for_symbol(symbol)
    if signal and isinstance(signal.get("date"), datetime):
        signal["date"] = pd.Timestamp(signal["date"]).strftime("%Y-%m-%d")
    return {"symbol": symbol, "history": history, "signal": signal}


@router.get("/stocks/{symbol}/quote")
async def stock_quote(symbol: str = Path(..., min_length=1, max_length=12)):
    """Live(ish) price for one symbol — intraday last when available, else last
    daily close, plus change vs previous close. yfinance call off the event loop."""
    q = await asyncio.to_thread(fetch_quote, symbol.upper())
    if q is None:
        raise HTTPException(404, f"no quote for {symbol}")
    return q


@router.get("/quotes")
async def quotes(symbols: str = Query(..., max_length=400)):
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


@router.get("/backtest/benchmark-set")
async def backtest_benchmark_set(cash_annual: float = 0.45, inflation_annual: float = 0.50):
    if cash_annual <= -1.0 or inflation_annual <= -1.0:
        raise HTTPException(400, "annual assumptions must be greater than -1.0")
    run = await latest_run()
    if run is None:
        raise HTTPException(404, "no backtest run yet")

    symbols = sorted({
        str(sym).upper()
        for row in run.rebalances
        for sym in (row.get("picks") or [])
        if sym
    })
    start = pd.Timestamp(run.start) - pd.DateOffset(days=10)
    fx, selected_panel = await asyncio.gather(
        load_series(FX, start=start.to_pydatetime()),
        load_panel(symbols, start=start.to_pydatetime()),
    )
    return _no_store_json(build_benchmark_set(
        run.model_dump(exclude={"id"}),
        fx=fx,
        selected_panel=selected_panel,
        cash_annual=cash_annual,
        inflation_annual=inflation_annual,
    ))


@router.get("/backtest/weight-ab/latest")
async def weight_ab_latest():
    run = await latest_weight_ab()
    if run is None:
        raise HTTPException(404, "no weight A/B run yet")
    d = run.model_dump(exclude={"id"})
    if isinstance(d.get("created_at"), datetime):
        d["created_at"] = pd.Timestamp(d["created_at"]).strftime("%Y-%m-%d %H:%M")
    return _no_store_json(d)


@router.get("/research/{name}/latest")
async def research_latest(name: str = Path(..., min_length=1, max_length=64)):
    run = await latest_research_run(name)
    if run is None:
        raise HTTPException(404, f"no research run named '{name}'")
    d = run.model_dump(exclude={"id"})
    if isinstance(d.get("created_at"), datetime):
        d["created_at"] = pd.Timestamp(d["created_at"]).strftime("%Y-%m-%d %H:%M")
    return _no_store_json(d)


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
