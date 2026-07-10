"""Phase 2 — data-quality audit + realistic cost model + cost sensitivity.

Data reality rules: real BIST data only, no look-ahead, survivorship-aware, realistic
costs (commission, BSMV-on-commission, liquidity slippage, ceiling/floor awareness).

Run from backend/:  uv run python -m research.phase2_costs
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import numpy as np

from research.harness import BASELINE_COST, CostModel, Params, get_frames, replay

OUT = Path(__file__).resolve().parent / "out"


def liquidity_profile(frames, p: Params):
    """ADV (median daily TRY turnover) of the names the strategy actually buys."""
    from research.harness import _combined, _select
    picked_adv, picked_lowliq = [], 0
    universe_adv = []
    for f in frames:
        combined = _combined(f, np.asarray(p.weights), p)
        picks = _select(f, combined, p)
        universe_adv.extend([a for a in f.adv_try.tolist() if a and not np.isnan(a)])
        for i in picks:
            a = f.adv_try[i]
            if a and not np.isnan(a):
                picked_adv.append(float(a))
                if a < 5_000_000:  # < 5M TRY/day = thin for a personal book
                    picked_lowliq += 1
    pa = np.array(picked_adv)
    ua = np.array(universe_adv)
    return {
        "picks_adv_try_median": round(float(np.median(pa)), 0),
        "picks_adv_try_p25": round(float(np.percentile(pa, 25)), 0),
        "picks_adv_try_p10": round(float(np.percentile(pa, 10)), 0),
        "picks_below_5M_try_pct": round(picked_lowliq / len(pa), 3),
        "universe_adv_try_median": round(float(np.median(ua)), 0),
        "n_picks_measured": len(pa),
    }


def ceiling_floor_check(frames):
    """BIST daily price limit is ±10%. Count holding-window days that hit the limit
    (a fill at our assumed price would be unrealistic on a locked limit day)."""
    locked_up = locked_down = total_days = 0
    for f in frames:
        for closes in f.path_close:
            if closes is None or len(closes) < 2:
                continue
            dr = closes[1:] / closes[:-1] - 1.0
            locked_up += int((dr > 0.095).sum())
            locked_down += int((dr < -0.095).sum())
            total_days += len(dr)
    return {
        "holding_days": total_days,
        "limit_up_days_pct": round(locked_up / max(1, total_days), 4),
        "limit_down_days_pct": round(locked_down / max(1, total_days), 4),
    }


def cost_sensitivity(frames3yr, p: Params):
    """Baseline metrics under increasingly realistic / conservative cost models."""
    models = {
        "production_20bps_rt": BASELINE_COST,  # 10 bps/side, nothing else
        "realistic_liquid": CostModel(
            slippage_bps_per_side=10.0, commission_bps_per_side=3.0, bsmv_rate=0.05),
        "realistic_plus_liquidity": CostModel(
            slippage_bps_per_side=10.0, commission_bps_per_side=3.0, bsmv_rate=0.05,
            liq_impact_coef=0.10, liq_cap_bps=40.0, portfolio_try=1_000_000.0),
        "conservative_30bps_side": CostModel(
            slippage_bps_per_side=25.0, commission_bps_per_side=5.0, bsmv_rate=0.05),
        "stress_50bps_side": CostModel(
            slippage_bps_per_side=45.0, commission_bps_per_side=5.0, bsmv_rate=0.05),
    }
    out = {}
    for name, cm in models.items():
        r = replay(frames3yr, p, cm)
        m = r.metrics
        out[name] = {
            "cagr": m["cagr"], "sharpe": m["sharpe"], "sortino": m["sortino"],
            "max_drawdown": m["max_drawdown"], "excess_cagr": m["excess_cagr"],
            "profit_factor": m["trade_profit_factor"], "trade_win_rate": m["trade_win_rate"],
            "expectancy": m["trade_expectancy"],
        }
    return out


async def main():
    frames = await get_frames()
    import pandas as pd

    from app.core.config import settings
    end = frames[-1].next_date
    win3 = [f for f in frames if f.date >= end - pd.DateOffset(years=settings.backtest_years)]
    p = Params()

    out = {
        "liquidity_profile": liquidity_profile(frames, p),
        "ceiling_floor_check": ceiling_floor_check(win3),
        "cost_sensitivity_3yr": cost_sensitivity(win3, p),
    }
    with open(OUT / "phase2_costs.json", "w") as fh:
        json.dump(out, fh, indent=2, default=str)
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    asyncio.run(main())
