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
from app.modules.backtest.repository import latest_calibration, latest_horizon_run, latest_research_run, latest_run, latest_weight_ab
from app.modules.fundamentals.repository import load_company_name_map
from app.modules.market_data.repository import BENCHMARK, FX, load_panel, load_series
from app.modules.market_data.yfinance_source import fetch_quote
from app.modules.pipeline.engine import load_full_panel
from app.modules.signals.repository import (
    available_months,
    latest_date,
    latest_signal_for_symbol,
    signal_dates_between,
    signals_for_date,
)
from app.modules.strategy.builtin import MOMENTUM_BREAKOUT
from app.modules.strategy.monthly_ops import (
    panel_close_before,
    build_liquidity_report,
    build_macro_risk,
    build_monthly_journal,
    build_rebalance_checklist,
    build_stop_monitor,
    operation_summary,
)
from app.modules.strategy.risk_adjustments import inverse_vol_weights

router = APIRouter(prefix="/api")

_BUYABLE = {"STRONG_BUY", "BUY"}
_MONTHLY_STRATEGY_ID = "momentum_breakout"
_MONTHLY_MODE = "live"
_MONTHLY_STOP_LOSS_PCT = 0.10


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


def _month_bounds(month: str | None, fallback: datetime) -> tuple[pd.Timestamp, pd.Timestamp]:
    if month:
        try:
            start = pd.Period(month, freq="M").to_timestamp()
        except ValueError as exc:
            raise HTTPException(400, "month must be formatted as YYYY-MM") from exc
    else:
        start = pd.Timestamp(fallback).to_period("M").to_timestamp()
    return start, start + pd.DateOffset(months=1)


async def _first_trading_day_between(start: pd.Timestamp, end: pd.Timestamp) -> datetime | None:
    benchmark = await load_series(BENCHMARK)
    if benchmark.empty:
        return None
    month_index = benchmark[(benchmark.index >= start) & (benchmark.index < end)].index
    if len(month_index) == 0:
        return None
    return pd.Timestamp(month_index.min()).to_pydatetime()


def _same_day(a: datetime | None, b: datetime | None) -> bool:
    if a is None or b is None:
        return False
    return pd.Timestamp(a).date() == pd.Timestamp(b).date()


def _monthly_strategy_pick(row: dict, rank: int, n_picks: int) -> dict:
    entry_price = row.get("last_price")
    target_weight = 1.0 / n_picks if n_picks else 0.0
    stop_price = None
    if isinstance(entry_price, (int, float)) and entry_price > 0:
        stop_price = round(float(entry_price) * (1 - _MONTHLY_STOP_LOSS_PCT), 2)
    return {
        **row,
        "rank": rank,
        "target_weight": round(target_weight, 6),
        "entry_price": entry_price,
        "entry_date": None,
        "entry_basis": "signal_close_pending_fill",
        "stop_price": stop_price,
        "execution_note": "Sepet sinyal akşamı çıkar; ertesi işlem günü al. -10% kapanış stopu dışında ay içinde dokunma.",
    }


def _build_stop_evidence(horizon_run) -> dict | None:
    """Monthly-panel evidence from the latest saved horizon snapshot.

    Uses the 1-month holding period (the panel's own cadence), baseline
    stop=None vs the stopped variant. Returns None when no snapshot exists
    yet (fresh deploy) — the panel shows a pending note instead of numbers
    from a stale engine.
    """
    if horizon_run is None:
        return None
    results = horizon_run.results or []
    base = next(
        (r for r in results if r.get("horizon_months") == 1 and r.get("stop_loss") is None),
        None,
    )
    stop = next(
        (r for r in results if r.get("horizon_months") == 1 and r.get("stop_loss")),
        None,
    )
    if base is None or stop is None:
        return None
    bm, sm = base.get("metrics", {}), stop.get("metrics", {})
    computed = pd.Timestamp(horizon_run.created_at).strftime("%Y-%m-%d")
    return {
        "baseline_final_equity_x": bm.get("final_equity_x"),
        "baseline_cagr": bm.get("cagr"),
        "baseline_max_drawdown": bm.get("max_drawdown"),
        "baseline_sharpe": bm.get("sharpe"),
        "stop_cash_final_equity_x": sm.get("final_equity_x"),
        "stop_cash_cagr": sm.get("cagr"),
        "stop_cash_max_drawdown": sm.get("max_drawdown"),
        "stop_cash_sharpe": sm.get("sharpe"),
        "stop_loss_pct": stop.get("stop_loss"),
        "window": f"{bm.get('start')} → {bm.get('end')}",
        "computed_at": computed,
        "execution": horizon_run.execution,
        "stop_cash_policy": getattr(horizon_run, "results", None) and next(
            (r.get("ppf_annual") for r in horizon_run.results if r.get("stop_loss")), 0.0
        ) or 0.0,
        "note": (
            f"Aylık sepetin {bm.get('start')} → {bm.get('end')} simülasyonu "
            f"(t+1 fill, stop nakdi T+2 sonrası PPF'te, {computed} koşusu); "
            f"TRY nominal, garanti performans değildir."
        ),
    }


def _apply_t_plus_1_fill(picks: list[dict], price_panel: dict, snapshot_dt: datetime) -> bool:
    """Re-anchor entry/stop to the first close AFTER the snapshot day.

    The snapshot's signals are computed from the snapshot day's closes at
    18:55 — the user can only buy the NEXT trading day. Anchoring entry to
    the snapshot close would make live P&L / stop levels systematically
    optimistic (same look-ahead the backtest engine's t+1 fill removes).
    Returns True when at least one pick has no post-snapshot bar yet (fresh
    month → signal close kept as a provisional anchor).
    """
    pending = False
    cutoff = pd.Timestamp(snapshot_dt).normalize() + pd.Timedelta(days=1)
    for pick in picks:
        df = price_panel.get(pick.get("symbol")) if price_panel else None
        after = df[df.index >= cutoff] if df is not None and not df.empty else None
        if after is None or after.empty:
            pending = True
            continue
        fill = float(after["adj_close"].iloc[0])
        if fill <= 0:
            pending = True
            continue
        pick["entry_price"] = round(fill, 2)
        pick["entry_date"] = str(pd.Timestamp(after.index[0]).date())
        pick["entry_basis"] = "t_plus_1_close"
        pick["stop_price"] = round(fill * (1 - _MONTHLY_STOP_LOSS_PCT), 2)
    return pending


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
    for p, w in zip(picks, weights, strict=False):
        p["portfolio_weight"] = round(float(w), 4)
    regime = rows[0]["regime"] if rows else None
    return {"date": date, "regime": regime, "top_n": settings.recommendation_top_n,
            "position_sizing": settings.position_sizing, "picks": picks}


@router.get("/strategy/monthly")
async def monthly_strategy(month: str | None = None):
    latest_dt = await latest_date(_MONTHLY_STRATEGY_ID, _MONTHLY_MODE)
    if latest_dt is None:
        raise HTTPException(404, "no signal snapshots found")

    start, end = _month_bounds(month, latest_dt)
    months_available, signal_dates, first_trading_day = await asyncio.gather(
        available_months(_MONTHLY_STRATEGY_ID, _MONTHLY_MODE),
        signal_dates_between(
            start.to_pydatetime(), end.to_pydatetime(), _MONTHLY_STRATEGY_ID, _MONTHLY_MODE
        ),
        _first_trading_day_between(start, end),
    )
    if not signal_dates:
        raise HTTPException(404, f"no signal snapshots found for {start.strftime('%Y-%m')}")

    opening_snapshot = None
    if first_trading_day is not None:
        opening_snapshot = next((d for d in signal_dates if _same_day(d, first_trading_day)), None)
    snapshot_dt = opening_snapshot or signal_dates[0]

    latest_in_month = (
        latest_dt
        if start <= pd.Timestamp(latest_dt) < end
        else signal_dates[-1]
    )

    names = await load_company_name_map()
    opening_rows, latest_rows = await asyncio.gather(
        signals_for_date(snapshot_dt, _MONTHLY_STRATEGY_ID, _MONTHLY_MODE),
        signals_for_date(latest_in_month, _MONTHLY_STRATEGY_ID, _MONTHLY_MODE),
    )
    opening_rows = _with_company_names(opening_rows, names)
    latest_rows = _with_company_names(latest_rows, names)

    top_n = settings.recommendation_top_n
    sector_cap = settings.backtest_sector_cap
    opening_picks = _select_picks(opening_rows, top_n, sector_cap)
    latest_picks = _select_picks(latest_rows, top_n, sector_cap)
    picks = [
        _monthly_strategy_pick(dict(row), rank, len(opening_picks))
        for rank, row in enumerate(opening_picks, start=1)
    ]

    opening_symbols = [p["symbol"] for p in opening_picks]
    latest_symbols = [p["symbol"] for p in latest_picks]
    opening_set, latest_set = set(opening_symbols), set(latest_symbols)
    removed = [s for s in opening_symbols if s not in latest_set]
    added = [s for s in latest_symbols if s not in opening_set]
    overlap = [s for s in opening_symbols if s in latest_set]

    warnings = []
    if first_trading_day is None:
        warnings.append("benchmark_first_trading_day_missing")
    elif opening_snapshot is None:
        warnings.append("opening_snapshot_missing_using_earliest_month_signal")
    if len(opening_picks) < top_n:
        warnings.append("sector_cap_or_buyable_pool_returned_fewer_than_top_n")
    if not _same_day(snapshot_dt, latest_in_month):
        warnings.append("latest_production_picks_differ_from_opening_snapshot")

    benchmark, fx, backtest_run, pick_price_panel, horizon_run = await asyncio.gather(
        load_series(BENCHMARK),
        load_series(FX),
        latest_run(),
        load_panel(opening_symbols, start=(start - pd.DateOffset(days=80)).to_pydatetime()),
        latest_horizon_run(),
    )

    def fmt(d: datetime | None) -> str | None:
        return pd.Timestamp(d).strftime("%Y-%m-%d") if d is not None else None

    snapshot_date = fmt(snapshot_dt)
    latest_signal_date = fmt(latest_in_month)
    latest_by_symbol = {row.get("symbol"): row for row in latest_rows}
    # Re-anchor entry/stop to the t+1 close (the first buyable price after
    # the snapshot's evening signal). Must run BEFORE the stop monitor so
    # breach checks use the real entry basis.
    if _apply_t_plus_1_fill(picks, pick_price_panel, snapshot_dt):
        warnings.append("t_plus_1_fill_pending_signal_close_anchor")
    evidence = _build_stop_evidence(horizon_run)
    if evidence is None:
        warnings.append("stop_evidence_snapshot_missing_run_weekly_backtest")
    stop_monitor = build_stop_monitor(
        picks, latest_by_symbol, price_panel=pick_price_panel, window_end=end
    )
    # Month-bounded reference price per pick: past months → month-end close,
    # current month → latest ingested close. The frontend uses this instead
    # of overlaying TODAY's live quote on a historical basket (RALYH Şubat-25:
    # giriş 77.57 iken bugünün 213.40'ıyla "+%175" gösteriliyordu).
    for pick in picks:
        pick["month_end_price"] = panel_close_before(
            pick_price_panel.get(pick.get("symbol")) if pick_price_panel else None, end
        )
    # Propagate sticky stop-outs onto the picks so the live basket P&L can
    # freeze the sold position at its stop (cash) instead of riding it.
    stopped_rows = {r["symbol"]: r for r in stop_monitor["rows"] if r.get("stopped_out")}
    for pick in picks:
        row = stopped_rows.get(pick.get("symbol"))
        pick["stopped_out"] = row is not None
        pick["stop_exit_date"] = row.get("stop_exit_date") if row else None
    liquidity = build_liquidity_report(picks, price_panel=pick_price_panel)
    macro_risk = build_macro_risk(opening_rows[0].get("regime") if opening_rows else None, benchmark, fx)
    monthly_journal = build_monthly_journal(start.strftime("%Y-%m"), backtest_run.rebalances if backtest_run else [])

    return _no_store_json({
        "strategy_id": _MONTHLY_STRATEGY_ID,
        "month": start.strftime("%Y-%m"),
        "available_months": months_available,
        "opening_trading_date": fmt(first_trading_day),
        "snapshot_date": snapshot_date,
        "latest_signal_date": latest_signal_date,
        "opening_snapshot_available": opening_snapshot is not None,
        "regime": opening_rows[0].get("regime") if opening_rows else None,
        "top_n": top_n,
        "sector_cap": sector_cap,
        "weighting": "equal",
        "stop_loss_pct": _MONTHLY_STOP_LOSS_PCT,
        "rebalance_time": "10:30",
        "execution_rule": (
            "Sepet, ayın ilk işlem günü akşamı (sinyal ~18:55) yayınlanır; "
            "ERTESİ işlem günü 10:30 civarı al, ay sonuna kadar tut. Giriş/stop "
            "seviyeleri o günün kapanışına (t+1) çıpalanır."
        ),
        "risk_rule": "Bir hisse ay içindeki kapanışta girişe (t+1 kapanışı) göre -10% altına inerse sat; satış bedeli T+2'de nakde döner, aynı gün PPF'e park et.",
        "cash_rule": "Stop parası ay sonuna kadar PPF'te kalır (aynı ay içinde yeni hisseye dönme); sonraki ayın sepet alım günü PPF'i sat (iade T+0) ve sermayeyi yeni sepete kat.",
        "picks": picks,
        "current_picks": [
            {
                "rank": rank,
                "symbol": row.get("symbol"),
                "company_name": row.get("company_name"),
                "combined_score": row.get("combined_score"),
                "label": row.get("label"),
                "sector": row.get("sector"),
            }
            for rank, row in enumerate(latest_picks, start=1)
        ],
        "drift": {
            "overlap_count": len(overlap),
            "changed_count": len(removed),
            "removed_from_latest": removed,
            "added_in_latest": added,
            "is_latest_same_snapshot": _same_day(snapshot_dt, latest_in_month),
        },
        "warnings": warnings,
        "evidence": evidence,
        "operations": {
            "summary": operation_summary(stop_monitor, liquidity, macro_risk),
            "checklist": build_rebalance_checklist(
                month=start.strftime("%Y-%m"),
                opening_snapshot_available=opening_snapshot is not None,
                picks_len=len(picks),
                top_n=top_n,
                snapshot_date=snapshot_date,
                latest_signal_date=latest_signal_date,
                drift_changed_count=len(removed),
            ),
            "stop_monitor": stop_monitor,
            "liquidity": liquidity,
            "macro_risk": macro_risk,
            "monthly_journal": monthly_journal,
        },
    })


@router.get("/strategy/horizon-backtest")
async def strategy_horizon_backtest(horizon_months: int | None = None):
    if horizon_months is not None and horizon_months <= 0:
        raise HTTPException(400, "horizon_months must be positive")
    horizons = (horizon_months,) if horizon_months is not None else (3, 6)
    return _no_store_json(await run_horizon_backtests(horizons=horizons))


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
