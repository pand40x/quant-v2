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
from app.modules.backtest.repository import latest_run
from app.modules.market_data.repository import BENCHMARK, load_panel
from app.modules.pipeline.engine import load_full_panel, run_at
from app.modules.pipeline.selection import select_sector_aware


@dataclass(slots=True)
class HorizonPeriod:
    date: str
    exit_date: str
    ret: float
    benchmark_ret: float
    picks: list[str]
    stopped: list[str]


def _horizon_rebalance_dates(monthly_rebal: list[pd.Timestamp], horizon_months: int) -> list[pd.Timestamp]:
    if horizon_months <= 0:
        raise ValueError("horizon_months must be positive")
    if len(monthly_rebal) < horizon_months + 1:
        return []
    last_complete = ((len(monthly_rebal) - 1) // horizon_months) * horizon_months
    return [pd.Timestamp(monthly_rebal[i]) for i in range(0, last_complete + 1, horizon_months)]


def _series_price_at(df: pd.DataFrame, at: pd.Timestamp) -> float | None:
    return _price_at(df, at)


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
    """Daily relative-value path of one position (see module docstring).

    `ppf_daily` > 0 parks the post-stop cash in a money-market fund (PPF):
    the frozen stop proceeds start compounding `ppf_settle_bars` trading
    days after the stop sale (BIST equity settlement is T+2 — the sale
    proceeds only become investable cash then; PPF redemption is T+0 so
    the next rebalance is unaffected). ppf_daily=0 = legacy idle cash.
    """
    entry = _series_price_at(df, entry_date)
    if entry is None or entry <= 0:
        return np.ones(len(dates), dtype=float), None

    stop_date: pd.Timestamp | None = None
    stop_value: float | None = None
    if stop_loss is not None:
        window = df[(df.index > entry_date) & (df.index <= exit_date)]
        hit = window[window["adj_close"] <= entry * (1.0 - stop_loss)]
        if not hit.empty:
            stop_date = pd.Timestamp(hit.index[0])
            stop_value = float(hit["adj_close"].iloc[0]) / entry - 2.0 * one_side_cost

    stop_pos: int | None = None
    if stop_date is not None:
        later = np.flatnonzero(dates >= stop_date)
        stop_pos = int(later[0]) if len(later) else None

    values: list[float] = []
    for i, d in enumerate(dates):
        if stop_date is not None and d >= stop_date and stop_value is not None:
            grown = stop_value
            if ppf_daily > 0.0 and stop_pos is not None:
                ppf_bars = max(0, i - stop_pos - ppf_settle_bars)
                grown = stop_value * (1.0 + ppf_daily) ** ppf_bars
            values.append(grown)
            continue
        price = _series_price_at(df, d)
        rel = (price / entry) if price and price > 0 else 1.0
        cost = 2.0 * one_side_cost if d >= exit_date else one_side_cost
        values.append(rel - cost)
    return np.asarray(values, dtype=float), (str(stop_date.date()) if stop_date is not None else None)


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
) -> list[str]:
    scored = run_at(panel, sector_of, candidates, at)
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
            lambda at=signal_date: _pick_symbols(panel, sector_of, candidates, at),
        )
        if previous is not None and symbols:
            turnovers.append(1.0 - len(previous.intersection(symbols)) / len(symbols))
        previous = set(symbols)

        # t+1 execution: picks are computed from signal-day closes (18:55);
        # the fill is the NEXT trading day's close. Shift both ends so
        # consecutive periods stay contiguous. Data-edge fallback: no later
        # bar → use the signal day itself.
        entry_date = _next_trading_day(bench.index, signal_date) or signal_date
        exit_date = _next_trading_day(bench.index, signal_exit) or signal_exit

        dates = bench[(bench.index >= entry_date) & (bench.index <= exit_date)].index
        if idx > 0:
            dates = dates[1:]
        if len(dates) == 0:
            continue

        stopped: list[str] = []
        if not symbols:
            relative = np.ones(len(dates), dtype=float)
        else:
            sleeves = []
            for symbol in symbols:
                df = panel.get(symbol)
                if df is None:
                    sleeves.append(np.ones(len(dates), dtype=float))
                    continue
                path, stop_date = _sleeve_path(
                    df, dates, entry_date, exit_date, stop_loss, one_side_cost,
                    ppf_daily=ppf_daily, ppf_settle_bars=ppf_settle_bars,
                )
                if stop_date is not None:
                    stopped.append(symbol)
                sleeves.append(path)
            relative = np.mean(np.vstack(sleeves), axis=0)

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
            )
        )
        equity *= 1.0 + period_ret

    curve = pd.concat(curve_parts)
    curve = curve[~curve.index.duplicated(keep="last")]
    benchmark = _benchmark_curve(bench, curve.index[0], curve.index[-1])
    metrics = _daily_metrics(curve, benchmark)

    return {
        "horizon_months": horizon_months,
        "stop_loss": stop_loss,
        "ppf_annual": ppf_annual if stop_loss else 0.0,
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
    """Next month's basket under a rotation policy (pure, deterministic).

    - full_replace : the production rule — new picks, period.
    - carry_winners: keep last month's PROFITABLE, un-stopped names; refill
      the empty slots from the new ranked list (rank order preserved).
    - carry_overlap: keep names that are STILL in the new ranked list (signal
      criterion instead of profit); refill likewise.
    Stopped names are never carried (their cash re-enters at the rebalance).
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


def _run_rotation_policy(
    panel: dict[str, pd.DataFrame],
    monthly_rebal: list[pd.Timestamp],
    pick_cache: dict[pd.Timestamp, list[str]],
    policy: str,
    stop_loss: float,
    n_top: int,
    ppf_annual: float = 0.0,
    ppf_settle_bars: int = 2,
) -> dict:
    """Monthly sim where the NEXT basket depends on this month's outcomes.

    Same daily sleeve/stop mechanics as the horizon engine (close-based stop,
    frozen-at-stop cash, t+1 execution); costs charged per CHANGED slot at
    each boundary (carried names trade nothing) plus one side per mid-month
    stop sale — the whole point of carrying is the turnover it avoids.
    """
    bench = panel[BENCHMARK]
    one_side = settings.backtest_slippage_bps / 10_000.0
    equity = 1.0
    curve_parts: list[pd.Series] = []
    monthly_net: list[float] = []
    basket: list[str] | None = None
    prev_period_basket: list[str] | None = None
    turnovers: list[float] = []
    n_stops = 0

    for idx in range(len(monthly_rebal) - 1):
        signal_date, signal_exit = monthly_rebal[idx], monthly_rebal[idx + 1]
        new_picks = pick_cache.get(signal_date, [])
        entry_date = _next_trading_day(bench.index, signal_date) or signal_date
        exit_date = _next_trading_day(bench.index, signal_exit) or signal_exit
        dates = bench[(bench.index >= entry_date) & (bench.index <= exit_date)].index
        if idx > 0:
            dates = dates[1:]
        if len(dates) == 0:
            continue

        # `basket` for THIS period was set at the end of the previous loop
        # (rotation) — or seeded from the new picks on the first period.
        # `prev_period_basket` is what we actually HELD last month; buys are
        # measured against it, not against the already-rotated basket.
        if basket is None:
            basket = list(new_picks)[:n_top]

        sleeves, gross_ret, stopped = [], {}, set()
        for symbol in basket:
            df = panel.get(symbol)
            if df is None:
                sleeves.append(np.ones(len(dates), dtype=float))
                gross_ret[symbol] = 0.0
                continue
            path, stop_date = _sleeve_path(
                df, dates, entry_date, exit_date, stop_loss, 0.0,
                ppf_daily=(1.0 + ppf_annual) ** (1.0 / 252.0) - 1.0 if ppf_annual > 0 else 0.0,
                ppf_settle_bars=ppf_settle_bars,
            )
            if stop_date is not None:
                stopped.add(symbol)
            sleeves.append(path)
            gross_ret[symbol] = float(path[-1] - 1.0)
        n_stops += len(stopped)

        relative = np.mean(np.vstack(sleeves), axis=0) if sleeves else np.ones(len(dates))

        # Boundary + intra-month costs for THIS period:
        prev_set = set(prev_period_basket) if prev_period_basket else set()
        buys = [s for s in basket if s not in prev_set]
        cost = one_side * (len(buys) + len(stopped)) / max(n_top, 1)
        turnovers.append(len(buys) / max(len(basket), 1))

        # Rotate for the NEXT period (uses this month's outcomes) and charge
        # the sells this period's exit causes.
        next_signal = monthly_rebal[idx + 1]
        next_picks = pick_cache.get(next_signal, [])
        is_last = idx + 2 >= len(monthly_rebal)
        if is_last or not next_picks:
            next_basket = []
        else:
            next_basket = rotate_basket(policy, basket, gross_ret, stopped, next_picks, n_top)
        survivors = set(basket) - stopped
        sells = [s for s in survivors if s not in set(next_basket)]
        cost += one_side * len(sells) / max(n_top, 1)

        period_net = float(relative[-1] - 1.0) - cost
        monthly_net.append(period_net)
        curve_parts.append(pd.Series(equity * (relative - cost), index=dates))
        equity *= 1.0 + period_net
        prev_period_basket = basket
        basket = next_basket if next_basket else None

    curve = pd.concat(curve_parts)
    curve = curve[~curve.index.duplicated(keep="last")]
    benchmark = _benchmark_curve(bench, curve.index[0], curve.index[-1])
    return {
        "policy": policy,
        "stop_loss": stop_loss,
        "ppf_annual": ppf_annual,
        "ppf_settle_bars": ppf_settle_bars,
        "periods": len(monthly_net),
        "metrics": _daily_metrics(curve, benchmark),
        "avg_turnover": round(float(np.mean(turnovers[1:])), 3) if len(turnovers) > 1 else 1.0,
        "total_stopped_names": n_stops,
    }


async def run_rotation_backtests(
    policies: Iterable[str] = ("full_replace", "carry_winners", "carry_overlap"),
    stop_loss: float = 0.10,
) -> dict:
    """A/B the monthly rotation policies on the saved production rebalances."""
    await init_db()
    run = await latest_run()
    if not run or not run.rebalances:
        raise RuntimeError("no saved backtest run; run the weekly backtest first")
    monthly_rebal, pick_cache, symbols = _pick_cache_from_rebalances(
        run.rebalances, pd.Timestamp(run.end).strftime("%Y-%m-%d")
    )
    panel = await load_panel(sorted(symbols | {BENCHMARK}), start=run.start)
    results = [
        _run_rotation_policy(panel, monthly_rebal, pick_cache, policy, stop_loss, settings.backtest_top_n)
        for policy in policies
    ]
    return {
        "strategy_id": "momentum_breakout",
        "top_n": settings.backtest_top_n,
        "stop_loss": stop_loss,
        "execution": "t_plus_1_close",
        "pick_source": "saved_monthly_backtest_rebalances",
        "results": results,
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
    panel = await load_panel(sorted(symbols | {BENCHMARK}), start=run.start)
    variants = [
        ("idle_cash", 0.0, 2),
        ("ppf_t_plus_2", ppf_annual, 2),
        ("ppf_t_plus_0", ppf_annual, 0),
    ]
    results = []
    for label, rate, settle in variants:
        r = _run_rotation_policy(
            panel, monthly_rebal, pick_cache, "full_replace",
            0.10, settings.backtest_top_n, ppf_annual=rate, ppf_settle_bars=settle,
        )
        r["variant"] = label
        results.append(r)
    return {
        "strategy_id": "momentum_breakout",
        "top_n": settings.backtest_top_n,
        "stop_loss": 0.10,
        "ppf_annual_assumption": ppf_annual,
        "execution": "t_plus_1_close",
        "pick_source": "saved_monthly_backtest_rebalances",
        "results": results,
    }


async def snapshot_horizon_runs() -> dict:
    """Compute the full horizon × stop A/B and persist it as a HorizonRun.

    Called by the weekly backtest cron right after the standard run, so the
    monthly panel's evidence block always reflects the current engine.
    """
    from datetime import UTC, datetime

    from app.modules.backtest.models import HorizonRun
    from app.modules.backtest.repository import save_horizon_run

    payload = await run_horizon_backtests(horizons=(1, 3, 6))
    run = HorizonRun(
        strategy_id=payload.get("strategy_id", "momentum_breakout"),
        created_at=datetime.now(UTC),
        execution=payload.get("execution", "t_plus_1_close"),
        pick_source=payload.get("pick_source", ""),
        top_n=payload.get("top_n", settings.backtest_top_n),
        sector_cap=payload.get("sector_cap"),
        slippage_bps=payload.get("slippage_bps_per_side", settings.backtest_slippage_bps),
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
        panel = await load_panel(sorted(symbols | {BENCHMARK}), start=run.start)
        sector_of: dict[str, str] = {}
        candidates: list[str] = []
    else:
        source = "live_recompute"
        panel, sector_of, candidates = await load_full_panel()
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
        )
        for stop_loss in stop_losses
        for horizon in horizons
    ]
    return {
        "strategy_id": "momentum_breakout",
        "top_n": settings.backtest_top_n,
        "sector_cap": settings.backtest_sector_cap,
        "weighting": "equal",
        "slippage_bps_per_side": settings.backtest_slippage_bps,
        "rebalance_anchor": "month_first_trading_day",
        "execution": "t_plus_1_close",
        "stop_cash_policy": "ppf_t_plus_2",
        "ppf_annual": settings.ppf_annual,
        "pick_source": source,
        "results": results,
    }
