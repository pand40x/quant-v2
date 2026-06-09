"""Deep diagnostics: real alpha question, drawdown timeline, conviction sizing,
and a Calmar/Sortino-focused overlay scan for the drawdown-reduction objective.

Run from backend/:  uv run python -m research.deep
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import numpy as np

from research.gate import split_frames
from research.harness import CostModel, Params, full_metrics, get_frames, replay

OUT = Path(__file__).resolve().parent / "out"
COST = CostModel(slippage_bps_per_side=10.0, commission_bps_per_side=3.0,
                 bsmv_rate=0.05, liq_impact_coef=0.10, liq_cap_bps=40.0)


def ew_universe(frames):
    """Equal-weight the WHOLE eligible universe each month (net of cost). This is the
    honest 'does selection add alpha?' benchmark — beating XU100 is easy in a nominal
    bull; beating equal-weight-own-universe is the real stock-selection test."""
    cost = COST.round_trip(1.0 / 50.0, np.nan)  # ~50 names, liquidity term ~0
    monthly, bench = [], []
    for f in frames:
        fwd = f.exit / f.entry - 1.0
        valid = ~np.isnan(fwd)
        monthly.append(float(fwd[valid].mean()) - cost if valid.any() else 0.0)
        bench.append(f.bench_ret)
    years = (frames[-1].next_date - frames[0].date).days / 365.25
    return full_metrics(monthly, bench, [], years), monthly


def drawdown_timeline(monthly, frames):
    eq = np.cumprod([1 + x for x in monthly])
    peak = np.maximum.accumulate(eq)
    dd = eq / peak - 1.0
    rows = []
    for i, f in enumerate(frames):
        rows.append({"date": str(f.date.date()), "regime": f.regime,
                     "ret": round(monthly[i], 4), "equity": round(float(eq[i]), 3),
                     "drawdown": round(float(dd[i]), 4)})
    trough = int(np.argmin(dd))
    return rows, {"max_dd": round(float(dd.min()), 4), "trough_date": rows[trough]["date"]}


def overlay_scan(frames):
    """Scan defensive overlays; report full + OOS-test Sharpe/Sortino/Calmar/maxDD/PF.
    Objective for the defensive deliverable: maximize Calmar while keeping CAGR drag small."""
    base = Params()
    base_full = replay(frames, base, COST).metrics
    _, te = split_frames(frames)
    base_test = replay(te, base, COST).metrics
    cands = {"baseline": base}
    for s in (0.12, 0.15, 0.18, 0.20, 0.25):
        cands[f"stop_{int(s*100)}"] = Params(stop_loss_pct=s)
    for t in (0.18, 0.20, 0.25, 0.30):
        cands[f"trail_{int(t*100)}"] = Params(trail_stop_pct=t)
    for v in (0.22, 0.25, 0.28, 0.30, 0.35):
        cands[f"voltgt_{int(v*100)}"] = Params(vol_target_annual=v)
    # combine the adopted drop_accel with the best defensive ideas
    from research.campaign1 import drop
    da = drop("momentum_acceleration")
    cands["drop_accel"] = Params(weights=da)
    for s in (0.15, 0.20):
        cands[f"drop_accel_stop_{int(s*100)}"] = Params(weights=da, stop_loss_pct=s)
    cands["drop_accel_voltgt_28"] = Params(weights=da, vol_target_annual=0.28)
    cands["drop_accel_score"] = Params(weights=da, position_sizing="score")
    cands["score_sizing"] = Params(position_sizing="score")
    cands["score_invvol"] = Params(position_sizing="score_invvol")

    rows = []
    for name, p in cands.items():
        rf = replay(frames, p, COST).metrics
        rt = replay(te, p, COST).metrics
        rows.append({
            "name": name,
            "full_sharpe": rf["sharpe"], "full_sortino": rf["sortino"], "full_calmar": rf["calmar"],
            "full_cagr": rf["cagr"], "full_maxdd": rf["max_drawdown"], "full_pf": rf["trade_profit_factor"],
            "d_cagr": round(rf["cagr"] - base_full["cagr"], 4),
            "d_maxdd": round(rf["max_drawdown"] - base_full["max_drawdown"], 4),
            "d_calmar": round(rf["calmar"] - base_full["calmar"], 3),
            "test_sharpe": rt["sharpe"], "d_test_sharpe": round(rt["sharpe"] - base_test["sharpe"], 3),
        })
    rows.sort(key=lambda r: r["full_calmar"], reverse=True)
    return rows, base_full


async def main():
    frames = await get_frames()
    base = Params()
    base_res = replay(frames, base, COST)

    ew_m, ew_monthly = ew_universe(frames)
    dd_rows, dd_info = drawdown_timeline(base_res.monthly, frames)
    worst_dd_window = sorted(dd_rows, key=lambda r: r["drawdown"])[:6]
    scan, base_full = overlay_scan(frames)

    out = {
        "alpha_check": {
            "strategy": {k: base_res.metrics[k] for k in
                         ["cagr", "sharpe", "sortino", "max_drawdown", "trade_profit_factor"]},
            "equal_weight_universe": {k: ew_m[k] for k in
                                      ["cagr", "sharpe", "sortino", "max_drawdown"]},
            "xu100": {"cagr": base_res.metrics["benchmark_cagr"],
                      "sharpe": base_res.metrics["benchmark_sharpe"],
                      "maxdd": base_res.metrics["benchmark_max_drawdown"]},
            "selection_excess_cagr_vs_ew_universe": round(base_res.metrics["cagr"] - ew_m["cagr"], 4),
            "selection_excess_sharpe_vs_ew_universe": round(base_res.metrics["sharpe"] - ew_m["sharpe"], 3),
        },
        "drawdown": {**dd_info, "worst_points": worst_dd_window},
        "overlay_scan_by_calmar": scan,
    }
    with open(OUT / "deep.json", "w") as fh:
        json.dump(out, fh, indent=2, default=str)

    print("=== ALPHA CHECK (does selection beat owning the whole universe?) ===")
    print(json.dumps(out["alpha_check"], indent=2, default=str))
    print(f"\n=== DRAWDOWN: max {dd_info['max_dd']} at {dd_info['trough_date']} ===")
    for r in worst_dd_window:
        print(f"  {r['date']} {r['regime']:7s} ret {r['ret']:+.3f} dd {r['drawdown']:+.3f}")
    print(f"\n=== OVERLAY SCAN (sorted by Calmar) — baseline cagr {base_full['cagr']} "
          f"maxdd {base_full['max_drawdown']} calmar {base_full['calmar']} ===")
    print(f"{'name':22s} {'calmar':6s} {'sortino':7s} {'fSharpe':7s} {'cagr':6s} {'maxdd':7s} {'dCagr':7s} {'dMaxdd':7s} {'dTestSh':7s} {'PF':5s}")
    for r in scan:
        print(f"{r['name']:22s} {r['full_calmar']:6.2f} {r['full_sortino']:7.2f} {r['full_sharpe']:7.2f} "
              f"{r['full_cagr']:6.2f} {r['full_maxdd']:+.3f} {r['d_cagr']:+.3f} {r['d_maxdd']:+.3f} "
              f"{r['d_test_sharpe']:+.2f}    {r['full_pf']:.2f}")


if __name__ == "__main__":
    asyncio.run(main())
