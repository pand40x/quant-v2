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
- Equal-weight top-8 sector-aware picks; cash if a month has no buyable names.
Benchmark: XU100 buy-and-hold over the same (t+1-shifted) window.
"""
from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd

from app.core.config import settings
from app.core.db import init_db
from app.modules.backtest.diagnostics import rebalance_diagnostic_fields
from app.modules.backtest.metrics import beta_alpha, metrics_from_monthly
from app.modules.backtest.models import BacktestRun
from app.modules.backtest.repository import save_run
from app.modules.market_data.repository import BENCHMARK
from app.modules.pipeline.engine import load_full_panel, run_at
from app.modules.pipeline.selection import select_sector_aware
from app.modules.strategy.builtin import MOMENTUM_BREAKOUT
from app.modules.strategy.config import StrategyConfig
from app.modules.strategy.risk_adjustments import inverse_vol_weights


def _price_at(df: pd.DataFrame, at: pd.Timestamp) -> float | None:
    w = df[df.index <= at]
    return float(w["adj_close"].iloc[-1]) if not w.empty else None


def _next_trading_day(calendar: pd.DatetimeIndex, after: pd.Timestamp) -> pd.Timestamp | None:
    """First calendar entry STRICTLY after `after` — the t+1 execution day."""
    later = calendar[calendar > after]
    return pd.Timestamp(later[0]) if len(later) else None


def _rebalance_dates(calendar: pd.DatetimeIndex, start: pd.Timestamp, end: pd.Timestamp) -> list[pd.Timestamp]:
    cal = calendar[(calendar >= start) & (calendar <= end)]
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
    bench = panel[BENCHMARK]

    end = bench.index.max()
    start = end - pd.DateOffset(years=settings.backtest_years)
    rebal = _rebalance_dates(bench.index, start, end)
    if len(rebal) < 4:
        raise RuntimeError("not enough history for the standard backtest")

    round_trip_cost = 2 * settings.backtest_slippage_bps / 10_000.0
    top_n, cap = settings.backtest_top_n, settings.backtest_sector_cap

    equity, bench_equity = 1.0, 1.0
    port_monthly: list[float] = []
    bench_monthly: list[float] = []
    curve: list[dict] = []
    rebalances: list[dict] = []

    curve.append({"date": str(rebal[0].date()), "strategy": 1.0, "benchmark": 1.0})

    for i in range(len(rebal) - 1):
        t, t_next = rebal[i], rebal[i + 1]
        # t+1 execution: signal from day-t closes, fill at the next trading
        # day's close. Fallback to the signal day only at the data edge
        # (no later bar exists), which keeps the final period usable.
        d_enter = _next_trading_day(bench.index, t) or t
        d_exit = _next_trading_day(bench.index, t_next) or t_next
        scored = run_at(panel, sector_of, candidates, t, config=cfg_strategy)
        regime = scored[0].regime if scored else "UNKNOWN"
        picks = select_sector_aware(scored, top_n, cap)

        rets = []
        vols = []
        for p in picks:
            df = panel.get(p.symbol)
            if df is None:
                continue
            entry = _price_at(df, d_enter)
            exit_ = _price_at(df, d_exit)
            if entry and exit_ and entry > 0:
                rets.append(exit_ / entry - 1.0 - round_trip_cost)
                vols.append(p.features.get("realized_vol_120d"))
        if not rets:
            period_ret = 0.0  # cash
        elif settings.position_sizing == "inverse_vol":
            w = inverse_vol_weights(vols)
            period_ret = sum(wi * ri for wi, ri in zip(w, rets, strict=True))
        else:
            period_ret = sum(rets) / len(rets)  # equal weight

        b_entry, b_exit = _price_at(bench, d_enter), _price_at(bench, d_exit)
        b_ret = (b_exit / b_entry - 1.0) if b_entry and b_exit else 0.0

        equity *= 1.0 + period_ret
        bench_equity *= 1.0 + b_ret
        port_monthly.append(period_ret)
        bench_monthly.append(b_ret)
        curve.append({
            "date": str(t_next.date()),
            "strategy": round(equity, 4),
            "benchmark": round(bench_equity, 4),
        })
        rebalances.append({
            "date": str(t.date()),
            "enter_date": str(d_enter.date()),
            "picks": [p.symbol for p in picks],
            "labels": [p.label for p in picks],
            "ret": round(period_ret, 4),
            "benchmark_ret": round(b_ret, 4),
            **rebalance_diagnostic_fields(period_ret, b_ret, regime),
        })

    years = (rebal[-1] - rebal[0]).days / 365.25
    metrics = metrics_from_monthly(port_monthly, years)
    bmetrics = metrics_from_monthly(bench_monthly, years)
    metrics.update(beta_alpha(port_monthly, bench_monthly))
    metrics["excess_cagr"] = round(metrics["cagr"] - bmetrics["cagr"], 4)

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
    }
