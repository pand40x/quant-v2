"""Standardized backtest — ONE fixed timerange (3 years), monthly rebalance.

Discipline:
- Look-ahead safe: at each rebalance date `t`, signals use only bars with ts <= t;
  execution is at the NEXT trading day's close (t+1 fill). The signal is
  computed from day-t closes at 18:55 IST — filling at that same close would
  require impossible foresight and systematically inflates momentum returns
  via the overnight drift. Realized return is measured t+1 -> (t_next)+1 so
  consecutive periods stay contiguous.
- Deterministic: picks come from the engine's (-combined, symbol) ordering.
- Honest cost: stock commission = 0, slippage = 10 bps per side (round trip per name).
- Configured position sizing (currently inverse-vol), top-12 sector-aware picks.
- Live monthly rule: -10% close stop; T+2 proceeds then PPF until rebalance.
- Daily marked curve for max drawdown; monthly returns for Sharpe/win rate.
Benchmark: XU100 buy-and-hold over the same (t+1-shifted) window.
"""
from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pandas as pd

from app.core.config import settings
from app.core.db import init_db
from app.modules.backtest.diagnostics import rebalance_diagnostic_fields
from app.modules.backtest.execution import price_on, sleeve_path
from app.modules.backtest.methodology import METHODOLOGY_VERSION
from app.modules.backtest.metrics import beta_alpha, metrics_from_monthly
from app.modules.backtest.models import BacktestRun
from app.modules.backtest.repository import save_run
from app.modules.market_data.repository import BENCHMARK
from app.modules.pipeline.engine import load_full_panel, run_at
from app.modules.pipeline.selection import select_sector_aware
from app.modules.strategy.builtin import MOMENTUM_BREAKOUT
from app.modules.strategy.config import StrategyConfig
from app.modules.strategy.risk_adjustments import inverse_vol_weights
from app.modules.universe.repository import listing_coverage, listing_periods_map


def _price_at(df: pd.DataFrame, at: pd.Timestamp) -> float | None:
    """Backward-compatible exact-fill helper; execution prices never backfill."""
    return price_on(df, at)


def _next_trading_day(calendar: pd.DatetimeIndex, after: pd.Timestamp) -> pd.Timestamp | None:
    """First calendar entry STRICTLY after `after` — the t+1 execution day."""
    later = calendar[calendar > after]
    return pd.Timestamp(later[0]) if len(later) else None


def _rebalance_dates(calendar: pd.DatetimeIndex, start: pd.Timestamp, end: pd.Timestamp) -> list[pd.Timestamp]:
    # Preserve the month-first anchor even when the rolling three-year cutoff
    # lands mid-month. Filtering at `start` first would make period 1 rebalance
    # on that arbitrary mid-month day.
    month_start = pd.Timestamp(start).to_period("M").start_time
    cal = calendar[(calendar >= month_start) & (calendar <= end)]
    if len(cal) == 0:
        return []
    df = pd.DataFrame(index=cal)
    df["ym"] = df.index.to_period("M")
    firsts = df.groupby("ym").apply(lambda g: g.index.min())
    return list(pd.DatetimeIndex(firsts.values))


async def run_standard_backtest(
    strategy: StrategyConfig | None = None,
    persist: bool = True,
) -> dict:
    """Standard fixed-window backtest. `strategy` overrides the production
    config for weight A/B research; `persist=False` skips saving so research
    runs never hijack latest_run() (panel journal / horizon reuse read it)."""
    await init_db()
    cfg_strategy = strategy or MOMENTUM_BREAKOUT
    panel, sector_of, candidates = await load_full_panel()
    listing_periods = await listing_periods_map()
    universe_audit = await listing_coverage(candidates)
    bench = panel[BENCHMARK]

    end = bench.index.max()
    start = end - pd.DateOffset(years=settings.backtest_years)
    rebal = _rebalance_dates(bench.index, start, end)
    if len(rebal) < 4:
        raise RuntimeError("not enough history for the standard backtest")

    one_side_cost = settings.backtest_slippage_bps / 10_000.0
    top_n, cap = settings.backtest_top_n, settings.backtest_sector_cap

    equity = 1.0
    port_monthly: list[float] = []
    bench_monthly: list[float] = []
    curve_parts: list[pd.Series] = []
    rebalances: list[dict] = []

    for i in range(len(rebal) - 1):
        t, t_next = rebal[i], rebal[i + 1]
        # t+1 execution: signal from day-t closes, fill at the next trading
        # day's close. A selected stock without that exact bar stays in cash;
        # execution never falls back to an older price.
        d_enter = _next_trading_day(bench.index, t)
        d_exit = _next_trading_day(bench.index, t_next)
        if d_enter is None or d_exit is None:
            continue  # incomplete t+1 execution period; never same-day fallback
        scored = run_at(
            panel,
            sector_of,
            candidates,
            t,
            config=cfg_strategy,
            listing_periods=listing_periods or None,
        )
        regime = scored[0].regime if scored else "UNKNOWN"
        picks = select_sector_aware(scored, top_n, cap)
        dates = pd.DatetimeIndex(
            bench[(bench.index >= d_enter) & (bench.index <= d_exit)].index
        )

        rets: list[float] = []
        vols: list[float | None] = []
        paths: list[np.ndarray] = []
        execution_rows: list[dict] = []
        for p in picks:
            df = panel.get(p.symbol)
            result = sleeve_path(
                df,
                dates,
                d_enter,
                d_exit,
                stop_loss=settings.monthly_stop_loss_pct,
                one_side_cost=one_side_cost,
                ppf_annual=settings.ppf_annual,
                ppf_settle_sessions=settings.ppf_settle_sessions,
            )
            ret = float(result.values[-1] - 1.0) if len(result.values) else 0.0
            rets.append(ret)
            paths.append(result.values)
            vols.append(p.features.get("realized_vol_120d"))
            execution_rows.append(
                {
                    "symbol": p.symbol,
                    "status": result.status,
                    "stop_date": result.stop_date,
                    "ret": round(ret, 6),
                }
            )
        if not rets:
            period_ret = 0.0  # cash
            relative = np.ones(len(dates), dtype=float)
        elif settings.position_sizing == "inverse_vol":
            w = inverse_vol_weights(vols)
            period_ret = sum(wi * ri for wi, ri in zip(w, rets, strict=True))
            relative = np.average(np.vstack(paths), axis=0, weights=np.asarray(w))
        else:
            period_ret = sum(rets) / len(rets)  # equal weight
            relative = np.mean(np.vstack(paths), axis=0)

        curve_dates = dates if i == 0 else dates[1:]
        curve_relative = relative if i == 0 else relative[1:]
        if len(curve_dates):
            curve_parts.append(pd.Series(equity * curve_relative, index=curve_dates))

        b_entry, b_exit = _price_at(bench, d_enter), _price_at(bench, d_exit)
        b_ret = (b_exit / b_entry - 1.0) if b_entry and b_exit else 0.0

        equity *= 1.0 + period_ret
        port_monthly.append(period_ret)
        bench_monthly.append(b_ret)
        rebalances.append({
            "date": str(t.date()),
            "enter_date": str(d_enter.date()),
            "exit_date": str(d_exit.date()),
            "picks": [p.symbol for p in picks],
            "labels": [p.label for p in picks],
            "ret": round(period_ret, 4),
            "benchmark_ret": round(b_ret, 4),
            "executions": execution_rows,
            "execution_valid": not any(
                row["status"] == "unresolved_exit" for row in execution_rows
            ),
            **rebalance_diagnostic_fields(period_ret, b_ret, regime),
        })

    years = (rebal[-1] - rebal[0]).days / 365.25
    metrics = metrics_from_monthly(port_monthly, years)
    bmetrics = metrics_from_monthly(bench_monthly, years)
    strategy_curve = pd.concat(curve_parts) if curve_parts else pd.Series(dtype=float)
    strategy_curve = strategy_curve[~strategy_curve.index.duplicated(keep="last")]
    initial = pd.Series([1.0], index=pd.DatetimeIndex([rebal[0]]))
    strategy_curve = pd.concat([initial, strategy_curve])
    strategy_curve = strategy_curve[~strategy_curve.index.duplicated(keep="first")].sort_index()
    first_fill = _next_trading_day(bench.index, rebal[0])
    if first_fill is None:
        raise RuntimeError("benchmark has no first t+1 execution session")
    first_benchmark_price = _price_at(bench, first_fill)
    if first_benchmark_price is None:
        raise RuntimeError("benchmark has no exact first execution price")
    benchmark_curve = (
        bench["adj_close"].reindex(strategy_curve.index).ffill() / first_benchmark_price
    )
    benchmark_curve.loc[rebal[0]] = 1.0
    metrics["max_drawdown"] = round(
        float((strategy_curve / strategy_curve.cummax() - 1.0).min()), 4
    )
    bmetrics["max_drawdown"] = round(
        float((benchmark_curve / benchmark_curve.cummax() - 1.0).min()), 4
    )
    metrics.update(beta_alpha(port_monthly, bench_monthly))
    metrics["excess_cagr"] = round(metrics["cagr"] - bmetrics["cagr"], 4)
    curve = [
        {
            "date": str(pd.Timestamp(date).date()),
            "strategy": round(float(strategy_curve.loc[date]), 4),
            "benchmark": round(float(benchmark_curve.loc[date]), 4),
        }
        for date in strategy_curve.index
    ]

    run = BacktestRun(
        strategy_id=cfg_strategy.id,
        created_at=datetime.now(UTC),
        start=rebal[0].to_pydatetime(),
        end=rebal[-1].to_pydatetime(),
        years=round(years, 2),
        rebalance="monthly",
        top_n=top_n,
        sector_cap=cap,
        slippage_bps=settings.backtest_slippage_bps,
        risk_adjustments={
            "atr_score_penalty_above": settings.atr_score_penalty_above,
            "atr_score_penalty_per_pct": settings.atr_score_penalty_per_pct,
            "high_vol_atr_pct": settings.high_vol_atr_pct,
            "position_sizing": settings.position_sizing,
            "stop_loss_pct": settings.monthly_stop_loss_pct,
            "ppf_annual": settings.ppf_annual,
            "ppf_settle_sessions": settings.ppf_settle_sessions,
        },
        methodology={
            "version": METHODOLOGY_VERSION,
            "universe": universe_audit,
            "execution_valid": all(row["execution_valid"] for row in rebalances),
            "performance_evidence_valid": universe_audit["survivorship_safe"]
            and universe_audit["sector_history_safe"]
            and all(row["execution_valid"] for row in rebalances),
        },
        metrics=metrics,
        benchmark_metrics=bmetrics,
        equity_curve=curve,
        rebalances=rebalances,
    )
    run_id = await save_run(run) if persist else None
    return {
        "run_id": run_id,
        "window": f"{rebal[0].date()} → {rebal[-1].date()} ({round(years,2)}y)",
        "rebalances": len(rebalances),
        "strategy": metrics,
        "benchmark": bmetrics,
        "execution_valid": all(row["execution_valid"] for row in rebalances),
        "universe": universe_audit,
        "performance_evidence_valid": universe_audit["survivorship_safe"]
        and universe_audit["sector_history_safe"]
        and all(row["execution_valid"] for row in rebalances),
        "execution": {
            "fill": "exact_t_plus_1_close",
            "position_sizing": settings.position_sizing,
            "stop_loss_pct": settings.monthly_stop_loss_pct,
            "stop_cash": "t_plus_2_then_ppf",
            "ppf_annual": settings.ppf_annual,
        },
    }
