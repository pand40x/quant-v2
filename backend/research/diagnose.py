"""Deterministic diagnostics producer — feeds the baseline report (Phase 1) and the
weakness diagnosis (Phase 3). Loads rich frames once and dumps one JSON artifact:
baseline full-suite metrics, per-year + per-regime breakdowns, worst months, trade
distribution, turnover, and per-factor information coefficients.

Run from backend/:  uv run python -m research.diagnose
"""
from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from app.core.config import settings
from app.modules.backtest.calibration import ALGO_IDS
from app.modules.backtest.metrics import trade_stats
from research.harness import BASELINE_COST, Params, _combined, _select, get_frames, replay

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) < 3:
        return 0.0
    ra = np.argsort(np.argsort(a)).astype(float)
    rb = np.argsort(np.argsort(b)).astype(float)
    ra -= ra.mean()
    rb -= rb.mean()
    d = np.sqrt((ra**2).sum() * (rb**2).sum())
    return float((ra * rb).sum() / d) if d > 0 else 0.0


def factor_ics(frames) -> dict:
    cost = 2 * settings.backtest_slippage_bps / 10_000.0
    out = {}
    for col, algo in enumerate(ALGO_IDS):
        ics = []
        for f in frames:
            fwd = f.exit / f.entry - 1.0 - cost
            v = f.scores[:, col]
            m = ~np.isnan(v) & ~np.isnan(fwd)
            if m.sum() >= 5:
                ics.append(_spearman(v[m], fwd[m]))
        arr = np.array(ics)
        if len(arr) == 0:
            out[algo] = {"mean_ic": 0.0, "t_stat": 0.0, "n": 0}
            continue
        sd = arr.std(ddof=1) if len(arr) > 1 else 0.0
        t = float(arr.mean() / (sd / np.sqrt(len(arr)))) if sd > 0 else 0.0
        out[algo] = {"mean_ic": round(float(arr.mean()), 4), "t_stat": round(t, 2), "n": len(arr)}
    return out


def turnover(frames, p: Params) -> float:
    prev: set[str] | None = None
    ts = []
    for f in frames:
        combined = _combined(f, np.asarray(p.weights), p)
        picks = _select(f, combined, p)
        names = {f.symbols[i] for i in picks}
        if prev is not None and (prev or names):
            ts.append(len(prev - names) / max(1, len(prev)))
        prev = names
    return round(float(np.mean(ts)), 3) if ts else 0.0


def window_3yr(frames):
    end = frames[-1].next_date
    start = end - pd.DateOffset(years=settings.backtest_years)
    return [f for f in frames if f.date >= start]


async def main() -> None:
    frames = await get_frames()
    win3 = window_3yr(frames)
    p = Params()

    res_full = replay(frames, p, BASELINE_COST)
    res_3yr = replay(win3, p, BASELINE_COST)

    # per-calendar-year
    yearly = {}
    by_year_port = defaultdict(list)
    by_year_bench = defaultdict(list)
    for f, r, b in zip(frames, res_full.monthly, res_full.bench_monthly, strict=True):
        y = f.date.year
        by_year_port[y].append(r)
        by_year_bench[y].append(b)
    for y in sorted(by_year_port):
        pr = np.prod([1 + x for x in by_year_port[y]]) - 1
        br = np.prod([1 + x for x in by_year_bench[y]]) - 1
        yearly[str(y)] = {
            "months": len(by_year_port[y]),
            "port_return": round(float(pr), 4),
            "bench_return": round(float(br), 4),
            "excess": round(float(pr - br), 4),
            "win_rate": round(float(np.mean([1 if x > 0 else 0 for x in by_year_port[y]])), 3),
        }

    # per-regime (month level + trade level)
    regime_month = defaultdict(lambda: {"port": [], "bench": []})
    for f, r, b in zip(frames, res_full.monthly, res_full.bench_monthly, strict=True):
        regime_month[f.regime]["port"].append(r)
        regime_month[f.regime]["bench"].append(b)
    regime = {}
    for rg, d in regime_month.items():
        regime[rg] = {
            "months": len(d["port"]),
            "avg_port": round(float(np.mean(d["port"])), 4),
            "avg_bench": round(float(np.mean(d["bench"])), 4),
            "avg_excess": round(float(np.mean(d["port"])) - float(np.mean(d["bench"])), 4),
            "win_rate": round(float(np.mean([1 if x > 0 else 0 for x in d["port"]])), 3),
        }
    regime_trades = defaultdict(list)
    for t in res_full.trades:
        regime_trades[t.regime].append(t.net)
    regime_trade_stats = {rg: trade_stats(v) for rg, v in regime_trades.items()}

    # monthly detail (full history)
    monthly = []
    for f, r, b in zip(frames, res_full.monthly, res_full.bench_monthly, strict=True):
        monthly.append({
            "date": str(f.date.date()), "regime": f.regime,
            "port": round(r, 4), "bench": round(b, 4), "excess": round(r - b, 4),
        })
    worst_months = sorted(monthly, key=lambda m: m["excess"])[:10]
    worst_abs = sorted(monthly, key=lambda m: m["port"])[:10]

    # trade distribution + worst individual trades + by-sector
    all_trades = [{"date": str(t.date.date()), "symbol": t.symbol, "regime": t.regime,
                   "gross": round(t.gross, 4), "net": round(t.net, 4), "stopped": t.stopped}
                  for t in res_full.trades]
    worst_trades = sorted(all_trades, key=lambda t: t["net"])[:20]
    best_trades = sorted(all_trades, key=lambda t: t["net"], reverse=True)[:10]

    # decile: are top-scored picks actually the best? (monotonicity of the signal)
    decile_fwd = defaultdict(list)
    cost = 2 * settings.backtest_slippage_bps / 10_000.0
    for f in frames:
        combined = _combined(f, np.asarray(p.weights), p)
        fwd = f.exit / f.entry - 1.0 - cost
        valid = ~np.isnan(combined)
        cv, fv = combined[valid], fwd[valid]
        if len(cv) < 10:
            continue
        order = np.argsort(-cv)
        n = len(order)
        for d in range(10):
            lo, hi = d * n // 10, (d + 1) * n // 10
            decile_fwd[d].extend(fv[order[lo:hi]].tolist())
    deciles = {str(d): round(float(np.mean(v)), 4) for d, v in sorted(decile_fwd.items()) if v}

    out = {
        "data": {
            "frames": len(frames),
            "window_full": f"{frames[0].date.date()} → {frames[-1].next_date.date()}",
            "frames_3yr": len(win3),
        },
        "baseline_3yr": res_3yr.metrics,
        "baseline_full": res_full.metrics,
        "turnover_monthly": turnover(frames, p),
        "yearly": yearly,
        "regime_month": regime,
        "regime_trade_stats": regime_trade_stats,
        "worst_months_by_excess": worst_months,
        "worst_months_abs": worst_abs,
        "worst_trades": worst_trades,
        "best_trades": best_trades,
        "factor_ic": factor_ics(frames),
        "score_decile_fwd_return": deciles,
    }
    path = OUT / "diagnostics.json"
    with open(path, "w") as fh:
        json.dump(out, fh, indent=2, default=str)
    print(f"wrote {path}")
    print(json.dumps({
        "baseline_3yr": {k: out["baseline_3yr"][k] for k in
                         ["cagr", "sharpe", "sortino", "calmar", "max_drawdown",
                          "trade_profit_factor", "trade_win_rate", "trade_expectancy"]},
        "turnover_monthly": out["turnover_monthly"],
        "regime_month": out["regime_month"],
        "factor_ic": out["factor_ic"],
        "score_decile_fwd_return": out["score_decile_fwd_return"],
    }, indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(main())
