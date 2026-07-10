"""Monthly strategy application service.

The API layer delegates here so snapshot selection, t+1 anchoring, stop evidence,
and operations assembly can be tested without an HTTP request.
"""
from __future__ import annotations

import asyncio
from datetime import datetime

import pandas as pd

from app.core.config import settings
from app.modules.backtest.repository import latest_horizon_run, latest_run
from app.modules.fundamentals.repository import load_company_name_map
from app.modules.market_data.repository import BENCHMARK, FX, load_panel, load_series
from app.modules.signals.repository import (
    available_months,
    latest_date,
    signal_dates_between,
    signals_for_date,
)
from app.modules.strategy.monthly_ops import (
    build_liquidity_report,
    build_macro_risk,
    build_monthly_journal,
    build_rebalance_checklist,
    build_stop_monitor,
    operation_summary,
    panel_close_before,
)
from app.modules.strategy.risk_adjustments import inverse_vol_weights

BUYABLE_LABELS = {"STRONG_BUY", "BUY"}
MONTHLY_STRATEGY_ID = "momentum_breakout"
MONTHLY_MODE = "live"
MONTHLY_STOP_LOSS_PCT = settings.monthly_stop_loss_pct


class InvalidStrategyMonth(ValueError):
    pass


class MonthlyStrategyNotFound(LookupError):
    pass


def with_company_names(rows: list[dict], names: dict[str, str]) -> list[dict]:
    if not names:
        return rows
    enriched = []
    for row in rows:
        symbol = row.get("symbol")
        if symbol in names and not row.get("company_name"):
            row = {**row, "company_name": names[symbol]}
        enriched.append(row)
    return enriched


def select_signal_picks(rows: list[dict], top_n: int, sector_cap: int) -> list[dict]:
    buyable = [
        row
        for row in rows
        if row.get("label") in BUYABLE_LABELS and row.get("combined_score") is not None
    ]
    buyable.sort(key=lambda row: (-row["combined_score"], row["symbol"]))
    picks: list[dict] = []
    per_sector: dict[str, int] = {}
    for row in buyable:
        sector = row.get("sector") or "?"
        if per_sector.get(sector, 0) >= sector_cap:
            continue
        picks.append(row)
        per_sector[sector] = per_sector.get(sector, 0) + 1
        if len(picks) >= top_n:
            break
    return picks


def month_bounds(month: str | None, fallback: datetime) -> tuple[pd.Timestamp, pd.Timestamp]:
    if month:
        try:
            start = pd.Period(month, freq="M").to_timestamp()
        except ValueError as exc:
            raise InvalidStrategyMonth("month must be formatted as YYYY-MM") from exc
    else:
        start = pd.Timestamp(fallback).to_period("M").to_timestamp()
    return start, start + pd.DateOffset(months=1)


async def first_trading_day_between(
    start: pd.Timestamp, end: pd.Timestamp
) -> datetime | None:
    benchmark = await load_series(BENCHMARK)
    if benchmark.empty:
        return None
    month_index = benchmark[(benchmark.index >= start) & (benchmark.index < end)].index
    if len(month_index) == 0:
        return None
    return pd.Timestamp(month_index.min()).to_pydatetime()


def same_day(first: datetime | None, second: datetime | None) -> bool:
    if first is None or second is None:
        return False
    return pd.Timestamp(first).date() == pd.Timestamp(second).date()


def monthly_strategy_pick(row: dict, rank: int, target_weight: float) -> dict:
    entry_price = row.get("last_price")
    stop_price = None
    if isinstance(entry_price, (int, float)) and entry_price > 0:
        stop_price = round(float(entry_price) * (1 - MONTHLY_STOP_LOSS_PCT), 2)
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


def build_stop_evidence(horizon_run) -> dict | None:
    """Build panel evidence from the latest saved one-month horizon pair."""
    if horizon_run is None or not getattr(
        horizon_run, "performance_evidence_valid", False
    ):
        return None
    results = horizon_run.results or []
    baseline = next(
        (
            result
            for result in results
            if result.get("horizon_months") == 1 and result.get("stop_loss") is None
        ),
        None,
    )
    stopped = next(
        (
            result
            for result in results
            if result.get("horizon_months") == 1 and result.get("stop_loss")
        ),
        None,
    )
    if baseline is None or stopped is None:
        return None
    baseline_metrics = baseline.get("metrics", {})
    stopped_metrics = stopped.get("metrics", {})
    computed = pd.Timestamp(horizon_run.created_at).strftime("%Y-%m-%d")
    ppf_annual = next(
        (result.get("ppf_annual") for result in results if result.get("stop_loss")),
        0.0,
    )
    return {
        "baseline_final_equity_x": baseline_metrics.get("final_equity_x"),
        "baseline_cagr": baseline_metrics.get("cagr"),
        "baseline_max_drawdown": baseline_metrics.get("max_drawdown"),
        "baseline_sharpe": baseline_metrics.get("sharpe"),
        "stop_cash_final_equity_x": stopped_metrics.get("final_equity_x"),
        "stop_cash_cagr": stopped_metrics.get("cagr"),
        "stop_cash_max_drawdown": stopped_metrics.get("max_drawdown"),
        "stop_cash_sharpe": stopped_metrics.get("sharpe"),
        "stop_loss_pct": stopped.get("stop_loss"),
        "window": f"{baseline_metrics.get('start')} → {baseline_metrics.get('end')}",
        "computed_at": computed,
        "execution": horizon_run.execution,
        "ppf_annual_assumption": ppf_annual or 0.0,
        "note": (
            f"Aylık sepetin {baseline_metrics.get('start')} → {baseline_metrics.get('end')} simülasyonu "
            f"(t+1 fill, stop nakdi T+2 sonrası PPF'te; yıllık PPF "
            f"varsayımı %{(ppf_annual or 0.0) * 100:.1f}; {computed} koşusu); "
            "TRY nominal, garanti performans değildir."
        ),
    }


def apply_t_plus_1_fill(
    picks: list[dict],
    price_panel: dict,
    snapshot_dt: datetime,
    reference_calendar: pd.DatetimeIndex,
) -> bool:
    """Re-anchor to the exact next exchange session; never fill a late stock bar."""
    pending = False
    snapshot = pd.Timestamp(snapshot_dt).tz_localize(None)
    calendar = pd.DatetimeIndex(reference_calendar).tz_localize(None)
    later = calendar[calendar > snapshot]
    if len(later) == 0:
        return bool(picks)
    fill_date = pd.Timestamp(later[0])
    for pick in picks:
        frame = price_panel.get(pick.get("symbol")) if price_panel else None
        if frame is None or frame.empty or fill_date not in frame.index:
            pending = True
            continue
        fill = float(frame.loc[fill_date, "adj_close"])
        if fill <= 0:
            pending = True
            continue
        pick["entry_price"] = round(fill, 2)
        pick["entry_date"] = str(fill_date.date())
        pick["entry_basis"] = "t_plus_1_close"
        pick["stop_price"] = round(fill * (1 - MONTHLY_STOP_LOSS_PCT), 2)
    return pending


def _format_date(value: datetime | None) -> str | None:
    return pd.Timestamp(value).strftime("%Y-%m-%d") if value is not None else None


async def build_monthly_strategy_payload(month: str | None = None) -> dict:
    latest_snapshot_date = await latest_date(MONTHLY_STRATEGY_ID, MONTHLY_MODE)
    if latest_snapshot_date is None:
        raise MonthlyStrategyNotFound("no signal snapshots found")

    start, end = month_bounds(month, latest_snapshot_date)
    months_available, signal_dates, first_trading_day = await asyncio.gather(
        available_months(MONTHLY_STRATEGY_ID, MONTHLY_MODE),
        signal_dates_between(
            start.to_pydatetime(), end.to_pydatetime(), MONTHLY_STRATEGY_ID, MONTHLY_MODE
        ),
        first_trading_day_between(start, end),
    )
    if not signal_dates:
        raise MonthlyStrategyNotFound(
            f"no signal snapshots found for {start.strftime('%Y-%m')}"
        )

    opening_snapshot = None
    if first_trading_day is not None:
        opening_snapshot = next(
            (date for date in signal_dates if same_day(date, first_trading_day)), None
        )
    snapshot_date = opening_snapshot or signal_dates[0]
    latest_in_month = (
        latest_snapshot_date
        if start <= pd.Timestamp(latest_snapshot_date) < end
        else signal_dates[-1]
    )

    names = await load_company_name_map()
    opening_rows, latest_rows = await asyncio.gather(
        signals_for_date(snapshot_date, MONTHLY_STRATEGY_ID, MONTHLY_MODE),
        signals_for_date(latest_in_month, MONTHLY_STRATEGY_ID, MONTHLY_MODE),
    )
    opening_rows = with_company_names(opening_rows, names)
    latest_rows = with_company_names(latest_rows, names)

    top_n = settings.recommendation_top_n
    sector_cap = settings.backtest_sector_cap
    opening_picks = select_signal_picks(opening_rows, top_n, sector_cap)
    latest_picks = select_signal_picks(latest_rows, top_n, sector_cap)
    if settings.position_sizing == "inverse_vol":
        target_weights = inverse_vol_weights(
            [row.get("features", {}).get("realized_vol_120d") for row in opening_picks]
        )
    else:
        target_weights = (
            [1.0 / len(opening_picks)] * len(opening_picks) if opening_picks else []
        )
    picks = [
        monthly_strategy_pick(dict(row), rank, target_weight)
        for rank, (row, target_weight) in enumerate(
            zip(opening_picks, target_weights, strict=True), start=1
        )
    ]

    opening_symbols = [pick["symbol"] for pick in opening_picks]
    latest_symbols = [pick["symbol"] for pick in latest_picks]
    opening_set, latest_set = set(opening_symbols), set(latest_symbols)
    removed = [symbol for symbol in opening_symbols if symbol not in latest_set]
    added = [symbol for symbol in latest_symbols if symbol not in opening_set]
    overlap = [symbol for symbol in opening_symbols if symbol in latest_set]

    warnings: list[str] = []
    if first_trading_day is None:
        warnings.append("benchmark_first_trading_day_missing")
    elif opening_snapshot is None:
        warnings.append("opening_snapshot_missing_using_earliest_month_signal")
    if len(opening_picks) < top_n:
        warnings.append("sector_cap_or_buyable_pool_returned_fewer_than_top_n")
    if not same_day(snapshot_date, latest_in_month):
        warnings.append("latest_production_picks_differ_from_opening_snapshot")

    benchmark, fx, backtest_run, price_panel, horizon_run = await asyncio.gather(
        load_series(BENCHMARK),
        load_series(FX),
        latest_run(),
        load_panel(opening_symbols, start=(start - pd.DateOffset(days=80)).to_pydatetime()),
        latest_horizon_run(),
    )

    formatted_snapshot_date = _format_date(snapshot_date)
    latest_signal_date = _format_date(latest_in_month)
    latest_by_symbol = {row.get("symbol"): row for row in latest_rows}
    if apply_t_plus_1_fill(picks, price_panel, snapshot_date, benchmark.index):
        warnings.append("t_plus_1_fill_pending_signal_close_anchor")
    next_month_sessions = pd.DatetimeIndex(benchmark.index[benchmark.index >= end])
    period_exit_date = (
        pd.Timestamp(next_month_sessions[1]) if len(next_month_sessions) >= 2 else None
    )
    # Helpers use an exclusive bound. Adding one calendar day includes the
    # exact planned t+1 exit close (and no later trading session).
    monitor_end = (
        period_exit_date + pd.Timedelta(days=1) if period_exit_date is not None else end
    )
    evidence = build_stop_evidence(horizon_run)
    if evidence is None:
        warnings.append("stop_evidence_snapshot_missing_run_weekly_backtest")
    stop_monitor = build_stop_monitor(
        picks, latest_by_symbol, price_panel=price_panel, window_end=monitor_end
    )
    for pick in picks:
        period_exit_price = panel_close_before(
            price_panel.get(pick.get("symbol")) if price_panel else None,
            monitor_end,
        )
        pick["period_exit_price"] = period_exit_price
        pick["month_end_price"] = period_exit_price  # backward-compatible API alias
    stopped_rows = {
        row["symbol"]: row for row in stop_monitor["rows"] if row.get("stopped_out")
    }
    for pick in picks:
        stopped_row = stopped_rows.get(pick.get("symbol"))
        pick["stopped_out"] = stopped_row is not None
        pick["stop_exit_date"] = (
            stopped_row.get("stop_exit_date") if stopped_row is not None else None
        )
        pick["stop_exit_price"] = (
            stopped_row.get("stop_exit_price") if stopped_row is not None else None
        )

    liquidity = build_liquidity_report(picks, price_panel=price_panel)
    regime = opening_rows[0].get("regime") if opening_rows else None
    macro_risk = build_macro_risk(regime, benchmark, fx)
    monthly_journal = build_monthly_journal(
        start.strftime("%Y-%m"), backtest_run.rebalances if backtest_run else []
    )

    return {
        "strategy_id": MONTHLY_STRATEGY_ID,
        "month": start.strftime("%Y-%m"),
        "period_exit_date": (
            str(period_exit_date.date()) if period_exit_date is not None else None
        ),
        "available_months": months_available,
        "opening_trading_date": _format_date(first_trading_day),
        "snapshot_date": formatted_snapshot_date,
        "latest_signal_date": latest_signal_date,
        "opening_snapshot_available": opening_snapshot is not None,
        "regime": regime,
        "top_n": top_n,
        "sector_cap": sector_cap,
        "weighting": settings.position_sizing,
        "stop_loss_pct": MONTHLY_STOP_LOSS_PCT,
        "rebalance_time": "kapanış",
        "execution_rule": (
            "Sepet, ayın ilk işlem günü akşamı (sinyal ~18:55) yayınlanır; "
            "ERTESİ işlem günü kapanışta al, ay sonuna kadar tut. Giriş/stop "
            "seviyeleri bu gerçekleşen t+1 kapanışına çıpalanır."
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
            "is_latest_same_snapshot": same_day(snapshot_date, latest_in_month),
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
                snapshot_date=formatted_snapshot_date,
                latest_signal_date=latest_signal_date,
                drift_changed_count=len(removed),
                position_sizing=settings.position_sizing,
            ),
            "stop_monitor": stop_monitor,
            "liquidity": liquidity,
            "macro_risk": macro_risk,
            "monthly_journal": monthly_journal,
        },
    }
