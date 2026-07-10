"""Research-only holding-period backtests for the monthly strategy basket."""
from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from app.core.config import settings
from app.core.db import init_db
from app.modules.backtest.engine import _next_trading_day, _price_at, _rebalance_dates
from app.modules.backtest.execution import price_on, sleeve_path
from app.modules.backtest.repository import latest_run
from app.modules.market_data.repository import BENCHMARK, load_panel
from app.modules.pipeline.engine import load_full_panel, run_at
from app.modules.pipeline.selection import select_sector_aware
from app.modules.strategy.risk_adjustments import inverse_vol_weights, realized_volatility_120d


@dataclass(slots=True)
class HorizonPeriod:
    date: str
    exit_date: str
    ret: float
    benchmark_ret: float
    picks: list[str]
    stopped: list[str]
    unresolved_exits: list[str]


def _horizon_rebalance_dates(monthly_rebal: list[pd.Timestamp], horizon_months: int) -> list[pd.Timestamp]:
    if horizon_months <= 0:
        raise ValueError("horizon_months must be positive")
    if len(monthly_rebal) < horizon_months + 1:
        return []
    last_complete = ((len(monthly_rebal) - 1) // horizon_months) * horizon_months
    return [pd.Timestamp(monthly_rebal[i]) for i in range(0, last_complete + 1, horizon_months)]


def _sleeve_path(
    df: pd.DataFrame,
    dates: pd.DatetimeIndex,
    entry_date: pd.Timestamp,
    exit_date: pd.Timestamp,
    stop_loss: float | None,
    one_side_cost: float,
    ppf_daily: float = 0.0,
    ppf_settle_bars: int = 2,
) -> tuple[np.ndarray, str | None]:
    annual = (1.0 + ppf_daily) ** 252.0 - 1.0 if ppf_daily > 0 else 0.0
    result = sleeve_path(
        df,
        dates,
        entry_date,
        exit_date,
        stop_loss=stop_loss,
        one_side_cost=one_side_cost,
        ppf_annual=annual,
        ppf_settle_sessions=ppf_settle_bars,
    )
    return result.values, result.stop_date


def _daily_metrics(curve: pd.Series, benchmark_curve: pd.Series) -> dict:
    curve = curve.dropna()
    benchmark_curve = benchmark_curve.reindex(curve.index).ffill().dropna()
    years = (curve.index[-1] - curve.index[0]).days / 365.25
    final = float(curve.iloc[-1] / curve.iloc[0])
    total = final - 1.0
    cagr = final ** (1.0 / years) - 1.0 if final > 0 and years > 0 else -1.0
    daily = curve.pct_change().dropna().to_numpy(dtype=float)
    std = float(daily.std(ddof=1)) if len(daily) > 1 else 0.0
    vol = std * math.sqrt(252)
    sharpe = float(daily.mean() / std * math.sqrt(252)) if std > 0 else 0.0
    drawdown = curve / curve.cummax() - 1.0

    bench_final = float(benchmark_curve.iloc[-1] / benchmark_curve.iloc[0])
    bench_cagr = bench_final ** (1.0 / years) - 1.0 if bench_final > 0 and years > 0 else -1.0
    bench_drawdown = benchmark_curve / benchmark_curve.cummax() - 1.0

    return {
        "start": str(curve.index[0].date()),
        "end": str(curve.index[-1].date()),
        "years": round(years, 2),
        "final_equity_x": round(final, 4),
        "total_return": round(total, 4),
        "cagr": round(cagr, 4),
        "vol_annual": round(vol, 4),
        "sharpe": round(sharpe, 3),
        "max_drawdown": round(float(drawdown.min()), 4),
        "benchmark_final_equity_x": round(bench_final, 4),
        "benchmark_cagr": round(bench_cagr, 4),
        "benchmark_max_drawdown": round(float(bench_drawdown.min()), 4),
        "excess_cagr": round(cagr - bench_cagr, 4),
    }


def _benchmark_curve(bench: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    series = bench[(bench.index >= start) & (bench.index <= end)]["adj_close"].copy()
    return series / float(series.iloc[0]) if not series.empty else pd.Series(dtype=float)


def _period_summary(periods: list[HorizonPeriod], turnovers: list[float]) -> dict:
    returns = np.array([p.ret for p in periods], dtype=float)
    excess = np.array([p.ret - p.benchmark_ret for p in periods], dtype=float)
    return {
        "avg_period_return": round(float(returns.mean()), 4) if len(returns) else 0.0,
        "median_period_return": round(float(np.median(returns)), 4) if len(returns) else 0.0,
        "best_period": round(float(returns.max()), 4) if len(returns) else 0.0,
        "worst_period": round(float(returns.min()), 4) if len(returns) else 0.0,
        "beat_periods": int((excess > 0).sum()) if len(excess) else 0,
        "beat_rate": round(float((excess > 0).mean()), 3) if len(excess) else 0.0,
        "avg_turnover": round(float(np.mean(turnovers)), 3) if turnovers else 0.0,
        "total_stopped_names": int(sum(len(p.stopped) for p in periods)),
    }


def _pick_symbols(
    panel: dict[str, pd.DataFrame],
    sector_of: dict[str, str],
    candidates: list[str],
    at: pd.Timestamp,
    listing_periods: dict[str, dict] | None = None,
) -> list[str]:
    scored = run_at(panel, sector_of, candidates, at, listing_periods=listing_periods)
    picks = select_sector_aware(scored, settings.backtest_top_n, settings.backtest_sector_cap)
    return [p.symbol for p in picks]


def _cached_pick_symbols(
    pick_cache: dict[pd.Timestamp, list[str]],
    at: pd.Timestamp,
    loader,
) -> list[str]:
    if at not in pick_cache:
        pick_cache[at] = loader()
    return pick_cache[at]


def _pick_cache_from_rebalances(
    rebalances: list[dict],
    final_exit_date: str,
) -> tuple[list[pd.Timestamp], dict[pd.Timestamp, list[str]], set[str]]:
    dates: list[pd.Timestamp] = []
    cache: dict[pd.Timestamp, list[str]] = {}
    symbols: set[str] = set()
    for row in rebalances:
        date = pd.Timestamp(row["date"])
        picks = [str(symbol) for symbol in row.get("picks", [])]
        dates.append(date)
        cache[date] = picks
        symbols.update(picks)
    dates.append(pd.Timestamp(final_exit_date))
    return dates, cache, symbols


def _run_horizon_with_panel(
    panel: dict[str, pd.DataFrame],
    sector_of: dict[str, str],
    candidates: list[str],
    monthly_rebal: list[pd.Timestamp],
    horizon_months: int,
    stop_loss: float | None,
    pick_cache: dict[pd.Timestamp, list[str]],
    ppf_annual: float = 0.0,
    ppf_settle_bars: int = 2,
    listing_periods: dict[str, dict] | None = None,
) -> dict:
    ppf_daily = (1.0 + ppf_annual) ** (1.0 / 252.0) - 1.0 if ppf_annual > 0 else 0.0
    bench = panel[BENCHMARK]
    rebal = _horizon_rebalance_dates(monthly_rebal, horizon_months)
    one_side_cost = settings.backtest_slippage_bps / 10_000.0
    equity = 1.0
    curve_parts: list[pd.Series] = []
    periods: list[HorizonPeriod] = []
    previous: set[str] | None = None
    turnovers: list[float] = []

    for idx in range(len(rebal) - 1):
        signal_date, signal_exit = rebal[idx], rebal[idx + 1]
        symbols = _cached_pick_symbols(
            pick_cache,
            signal_date,
            lambda at=signal_date: _pick_symbols(
                panel, sector_of, candidates, at, listing_periods
            ),
        )
        if previous is not None and symbols:
            turnovers.append(1.0 - len(previous.intersection(symbols)) / len(symbols))
        previous = set(symbols)

        # t+1 execution: picks are computed from signal-day closes (18:55);
        # the fill is the NEXT trading day's close. Shift both ends so
        # consecutive periods stay contiguous. Incomplete t+1 periods are
        # skipped; same-day fills are never substituted.
        entry_date = _next_trading_day(bench.index, signal_date)
        exit_date = _next_trading_day(bench.index, signal_exit)
        if entry_date is None or exit_date is None:
            continue

        dates = bench[(bench.index >= entry_date) & (bench.index <= exit_date)].index
        if idx > 0:
            dates = dates[1:]
        if len(dates) == 0:
            continue

        stopped: list[str] = []
        unresolved_exits: list[str] = []
        if not symbols:
            relative = np.ones(len(dates), dtype=float)
        else:
            sleeves = []
            vols: list[float | None] = []
            for symbol in symbols:
                df = panel.get(symbol)
                if df is None:
                    sleeves.append(np.ones(len(dates), dtype=float))
                    vols.append(None)
                    continue
                vols.append(realized_volatility_120d(df["adj_close"], signal_date))
                path, stop_date = _sleeve_path(
                    df, dates, entry_date, exit_date, stop_loss, one_side_cost,
                    ppf_daily=ppf_daily, ppf_settle_bars=ppf_settle_bars,
                )
                if stop_date is not None:
                    stopped.append(symbol)
                elif price_on(df, entry_date) is not None and price_on(df, exit_date) is None:
                    unresolved_exits.append(symbol)
                sleeves.append(path)
            if settings.position_sizing == "inverse_vol":
                weights = np.asarray(inverse_vol_weights(vols), dtype=float)
            else:
                weights = np.full(len(sleeves), 1.0 / len(sleeves))
            relative = np.average(np.vstack(sleeves), axis=0, weights=weights)

        curve_parts.append(pd.Series(equity * relative, index=dates))
        period_ret = float(relative[-1] - 1.0)
        b_entry = _price_at(bench, entry_date)
        b_exit = _price_at(bench, exit_date)
        benchmark_ret = (b_exit / b_entry - 1.0) if b_entry and b_exit else 0.0
        periods.append(
            HorizonPeriod(
                date=str(entry_date.date()),
                exit_date=str(exit_date.date()),
                ret=period_ret,
                benchmark_ret=float(benchmark_ret),
                picks=symbols,
                stopped=stopped,
                unresolved_exits=unresolved_exits,
            )
        )
        equity *= 1.0 + period_ret

    curve = pd.concat(curve_parts)
    curve = curve[~curve.index.duplicated(keep="last")]
    # Preserve starting capital before the first t+1 buy. Without this point,
    # _daily_metrics divides by the already-costed first sleeve value and
    # silently cancels entry slippage (and first-day drawdown).
    initial_date = pd.Timestamp(rebal[0])
    curve = pd.concat([pd.Series([1.0], index=[initial_date]), curve])
    curve = curve[~curve.index.duplicated(keep="first")].sort_index()
    first_entry = _next_trading_day(bench.index, initial_date)
    if first_entry is None:
        raise RuntimeError("benchmark has no first t+1 execution session")
    first_price = price_on(bench, first_entry)
    if first_price is None:
        raise RuntimeError("benchmark has no exact first execution price")
    benchmark = bench["adj_close"].reindex(curve.index).ffill() / first_price
    benchmark.loc[initial_date] = 1.0
    metrics = _daily_metrics(curve, benchmark)

    return {
        "horizon_months": horizon_months,
        "stop_loss": stop_loss,
        "ppf_annual": ppf_annual if stop_loss else 0.0,
        "position_sizing": settings.position_sizing,
        "execution_valid": not any(period.unresolved_exits for period in periods),
        "periods": len(periods),
        "metrics": metrics,
        "period_summary": _period_summary(periods, turnovers),
        "last_period": asdict(periods[-1]) if periods else None,
    }


def rotate_basket(
    policy: str,
    prev: list[str] | None,
    prev_ret: dict[str, float],
    stopped: set[str],
    new_picks: list[str],
    n_top: int,
) -> list[str]:
    """Construct a hypothetical next basket (pure, deterministic; no returns).

    - full_replace : the production rule — new picks, period.
    - carry_winners: keep last month's PROFITABLE, un-stopped names; refill
      the empty slots from the new ranked list (rank order preserved).
    - carry_overlap: keep names that are STILL in the new ranked list (signal
      criterion instead of profit); refill likewise.
    Stopped names are never carried. This helper does not claim a valid P&L
    model; a carry simulation needs position-level entry/stop/cash state across
    month boundaries.
    """
    if policy == "full_replace" or not prev:
        return list(new_picks)[:n_top]
    if policy == "carry_winners":
        keep = [s for s in prev if s not in stopped and prev_ret.get(s, 0.0) > 0.0]
    elif policy == "carry_overlap":
        new_set = set(new_picks)
        keep = [s for s in prev if s not in stopped and s in new_set]
    else:
        raise ValueError(f"unknown rotation policy: {policy}")
    keep = keep[:n_top]
    fill = [s for s in new_picks if s not in keep][: n_top - len(keep)]
    return keep + fill


async def run_rotation_backtests(
    policies: Iterable[str] = ("full_replace", "carry_winners", "carry_overlap"),
    stop_loss: float = 0.10,
) -> dict:
    """Retired: the old carry simulation lost cross-month position state."""
    return {
        "strategy_id": "momentum_breakout",
        "status": "retired_invalid_methodology",
        "requested_policies": list(policies),
        "requested_stop_loss": stop_loss,
        "results": [],
        "reason": (
            "Carry returns require persistent entry price, sticky stop state, "
            "settlement cash, and exact boundary trades. Monthly aggregate Frames "
            "cannot reconstruct those states, so prior rotation metrics are invalid."
        ),
    }


async def run_stop_cash_backtests(ppf_annual: float = 0.45) -> dict:
    """A/B the treatment of mid-month stop proceeds under the production
    rotation (full basket replacement): idle 0% vs PPF with T+2 settlement
    vs PPF with T+0 (theoretical upper bound if settlement were instant)."""
    await init_db()
    run = await latest_run()
    if not run or not run.rebalances:
        raise RuntimeError("no saved backtest run; run the weekly backtest first")
    monthly_rebal, pick_cache, symbols = _pick_cache_from_rebalances(
        run.rebalances, pd.Timestamp(run.end).strftime("%Y-%m-%d")
    )
    # Full history is required for the first rebalance's 120-session inverse-vol
    # estimate; loading from run.start silently changed its weights to equal.
    panel = await load_panel(sorted(symbols | {BENCHMARK}))
    variants = [
        ("idle_cash", 0.0, 2),
        ("ppf_t_plus_2", ppf_annual, 2),
        ("ppf_t_plus_0", ppf_annual, 0),
    ]
    results = []
    for label, rate, settle in variants:
        r = _run_horizon_with_panel(
            panel,
            {},
            [],
            monthly_rebal,
            1,
            settings.monthly_stop_loss_pct,
            pick_cache,
            ppf_annual=rate,
            ppf_settle_bars=settle,
        )
        r["variant"] = label
        results.append(r)
    evidence_valid = bool(
        run.methodology.get("performance_evidence_valid", False)
        and all(result["execution_valid"] for result in results)
    )
    return {
        "strategy_id": "momentum_breakout",
        "top_n": settings.backtest_top_n,
        "stop_loss": settings.monthly_stop_loss_pct,
        "ppf_annual_assumption": ppf_annual,
        "execution": "t_plus_1_close",
        "pick_source": "saved_monthly_backtest_rebalances",
        "performance_evidence_valid": evidence_valid,
        "results": results,
    }


async def snapshot_horizon_runs() -> dict:
    """Compute the full horizon × stop A/B and persist it as a HorizonRun.

    Called by the weekly backtest cron right after the standard run, so the
    monthly panel's evidence block always reflects the current engine.
    """
    from datetime import UTC, datetime

    from app.modules.backtest.methodology import METHODOLOGY_VERSION
    from app.modules.backtest.models import HorizonRun
    from app.modules.backtest.repository import save_horizon_run

    payload = await run_horizon_backtests(horizons=(1, 3, 6))
    run = HorizonRun(
        strategy_id=payload.get("strategy_id", "momentum_breakout"),
        methodology_version=METHODOLOGY_VERSION,
        created_at=datetime.now(UTC),
        execution=payload.get("execution", "t_plus_1_close"),
        pick_source=payload.get("pick_source", ""),
        top_n=payload.get("top_n", settings.backtest_top_n),
        sector_cap=payload.get("sector_cap"),
        slippage_bps=payload.get("slippage_bps_per_side", settings.backtest_slippage_bps),
        performance_evidence_valid=payload.get("performance_evidence_valid", False),
        results=payload.get("results", []),
    )
    run_id = await save_horizon_run(run)
    return {"horizon_run_id": run_id, "n_results": len(run.results)}


async def run_horizon_backtests(
    horizons: Iterable[int] = (1, 3, 6),
    stop_losses: Iterable[float | None] = (None, 0.10),
) -> dict:
    await init_db()
    run = await latest_run()
    source = "saved_monthly_backtest_rebalances"
    if run and run.rebalances:
        monthly_rebal, pick_cache, symbols = _pick_cache_from_rebalances(
            run.rebalances,
            pd.Timestamp(run.end).strftime("%Y-%m-%d"),
        )
        # Preserve the first rebalance's volatility lookback for inverse-vol sizing.
        panel = await load_panel(sorted(symbols | {BENCHMARK}))
        sector_of: dict[str, str] = {}
        candidates: list[str] = []
        listing_periods: dict[str, dict] | None = None
        universe_evidence_valid = bool(
            run.methodology.get("performance_evidence_valid", False)
        )
    else:
        source = "live_recompute"
        panel, sector_of, candidates = await load_full_panel()
        from app.modules.universe.repository import listing_coverage, listing_periods_map

        listing_periods = await listing_periods_map()
        universe_audit = await listing_coverage(candidates)
        universe_evidence_valid = bool(
            universe_audit["survivorship_safe"]
            and universe_audit["sector_history_safe"]
        )
        bench = panel[BENCHMARK]
        end = pd.Timestamp(bench.index.max())
        start = end - pd.DateOffset(years=settings.backtest_years)
        monthly_rebal = _rebalance_dates(bench.index, start, end)
        pick_cache: dict[pd.Timestamp, list[str]] = {}
    results = [
        _run_horizon_with_panel(
            panel,
            sector_of,
            candidates,
            monthly_rebal,
            horizon,
            stop_loss,
            pick_cache,
            # Adopted rule (Faz 6d): stop proceeds settle T+2, then sit in a
            # money-market fund until the next rebalance. Baseline (no-stop)
            # legs have no mid-month cash, so the parameter is inert there.
            ppf_annual=settings.ppf_annual if stop_loss else 0.0,
            ppf_settle_bars=settings.ppf_settle_sessions,
            listing_periods=listing_periods or None,
        )
        for stop_loss in stop_losses
        for horizon in horizons
    ]
    performance_evidence_valid = universe_evidence_valid and all(
        result["execution_valid"] for result in results
    )
    return {
        "strategy_id": "momentum_breakout",
        "top_n": settings.backtest_top_n,
        "sector_cap": settings.backtest_sector_cap,
        "weighting": settings.position_sizing,
        "slippage_bps_per_side": settings.backtest_slippage_bps,
        "rebalance_anchor": "month_first_trading_day",
        "execution": "t_plus_1_close",
        "stop_cash_policy": "ppf_t_plus_2",
        "ppf_annual": settings.ppf_annual,
        "pick_source": source,
        "performance_evidence_valid": performance_evidence_valid,
        "results": results,
    }
