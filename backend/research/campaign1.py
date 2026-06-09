"""Phase 5 campaign #1 — evidence-based candidates through the strict double gate.

All candidates use the cached rich frames (instant). DSR is deflated by the whole
campaign's trial count so we honestly pay for multiple testing.

Run from backend/:  uv run python -m research.campaign1
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import numpy as np

from app.modules.backtest.calibration import ALGO_IDS, DEFAULT_W, _sharpe_moments
from research.gate import evaluate_candidate, split_frames
from research.harness import CostModel, Params, get_frames, replay

OUT = Path(__file__).resolve().parent / "out"
IDX = {a: i for i, a in enumerate(ALGO_IDS)}
COST = CostModel(slippage_bps_per_side=10.0, commission_bps_per_side=3.0,
                 bsmv_rate=0.05, liq_impact_coef=0.10, liq_cap_bps=40.0)


def drop(*names: str) -> tuple[float, ...]:
    """Set the named factors' weights to 0, redistributing proportionally to the rest
    so Σweights and the score level are preserved."""
    w = np.array(DEFAULT_W, dtype=float)
    drop_idx = [IDX[n] for n in names]
    freed = w[drop_idx].sum()
    keep = np.array([i for i in range(len(w)) if i not in drop_idx])
    w_new = w.copy()
    w_new[drop_idx] = 0.0
    w_new[keep] = w[keep] + freed * w[keep] / w[keep].sum()
    return tuple(float(x) for x in w_new)


def equal_on(*names: str) -> tuple[float, ...]:
    """Equal weight on the named factors, zero on the rest (Σ = original total)."""
    w = np.zeros(len(DEFAULT_W))
    total = float(DEFAULT_W.sum())
    for n in names:
        w[IDX[n]] = total / len(names)
    return tuple(float(x) for x in w)


def candidates() -> list[tuple[str, Params]]:
    P = Params  # baseline defaults
    c: list[tuple[str, Params]] = []
    # --- factor weighting (the negative-IC evidence) ---
    c.append(("drop_sectorrot", P(weights=drop("sector_rotation_short"))))
    c.append(("drop_accel", P(weights=drop("momentum_acceleration"))))
    c.append(("drop_sectorrot_accel", P(weights=drop("sector_rotation_short", "momentum_acceleration"))))
    c.append(("drop_4noise", P(weights=drop("sector_rotation_short", "momentum_acceleration",
                                            "mean_reversion_rsi", "short_momentum_3_1"))))
    c.append(("parsimony_5eq", P(weights=equal_on("momentum_12_1", "trend_leaders", "fifty_two_week",
                                                  "relative_breakout_vs_index", "residual_momentum"))))
    c.append(("parsimony_3core_eq", P(weights=equal_on("momentum_12_1", "trend_leaders", "fifty_two_week"))))
    c.append(("drop_sectorrot_buy35", P(weights=drop("sector_rotation_short"), buy_threshold=35.0)))
    c.append(("drop_both_buy35", P(weights=drop("sector_rotation_short", "momentum_acceleration"), buy_threshold=35.0)))
    # --- selection grid ---
    c.append(("top10_cap2", P(top_n=10)))
    c.append(("top8_cap2", P(top_n=8)))
    c.append(("top14_cap3", P(top_n=14, cap=3)))
    c.append(("top6_cap2", P(top_n=6)))
    # --- sizing ---
    c.append(("equal_weight", P(position_sizing="equal")))
    # --- risk overlays ---
    c.append(("regime_bear_half", P(regime_exposure={"BEAR": 0.5, "PANIC": 0.0})))
    c.append(("regime_bear_zero", P(regime_exposure={"BEAR": 0.0, "PANIC": 0.0})))
    c.append(("stop_15", P(stop_loss_pct=0.15)))
    c.append(("stop_20", P(stop_loss_pct=0.20)))
    c.append(("stop_25", P(stop_loss_pct=0.25)))
    c.append(("trail_20", P(trail_stop_pct=0.20)))
    c.append(("trail_25", P(trail_stop_pct=0.25)))
    c.append(("vol_target_30", P(vol_target_annual=0.30)))
    c.append(("vol_target_25", P(vol_target_annual=0.25)))
    # --- combos of the strongest leads ---
    c.append(("drop_both_top10", P(weights=drop("sector_rotation_short", "momentum_acceleration"), top_n=10)))
    c.append(("drop_both_stop25", P(weights=drop("sector_rotation_short", "momentum_acceleration"), stop_loss_pct=0.25)))
    c.append(("drop_both_voltgt30", P(weights=drop("sector_rotation_short", "momentum_acceleration"), vol_target_annual=0.30)))
    return c


async def main():
    frames = await get_frames()
    base = Params()
    cands = candidates()

    # baseline metrics for reference
    base_full = replay(frames, base, COST).metrics
    print(f"BASELINE full: sharpe {base_full['sharpe']} cagr {base_full['cagr']} "
          f"maxdd {base_full['max_drawdown']} PF {base_full['trade_profit_factor']}")

    # pass 1: collect OOS test per-period sharpe of every trial (for DSR variance)
    _, te = split_frames(frames)
    trial_pp = []
    for _, p in cands:
        sr, *_ = _sharpe_moments(replay(te, p, COST).monthly)
        trial_pp.append(sr)
    n_trials = len(cands)

    # pass 2: full gate
    rows = []
    for name, p in cands:
        r = evaluate_candidate(frames, base, p, COST, n_trials, trial_pp)
        rows.append({"name": name, **r})

    rows.sort(key=lambda r: (r["adopt"], r["full"]["d_sharpe"], r["dsr"]), reverse=True)
    with open(OUT / "campaign1.json", "w") as fh:
        json.dump({"baseline_full": base_full, "n_trials": n_trials, "results": rows}, fh, indent=2, default=str)

    print(f"\n{'candidate':24s} {'adopt':5s} {'tΔSh':6s} {'fΔSh':6s} {'fΔcagr':7s} "
          f"{'dsr':5s} {'folds':6s} {'PF':5s} {'maxdd':7s}")
    for r in rows:
        print(f"{r['name']:24s} {str(r['adopt']):5s} {r['test']['d_sharpe']:+.2f}  "
              f"{r['full']['d_sharpe']:+.2f}  {r['full']['d_cagr']:+.3f}  {r['dsr']:.2f}  "
              f"{r['pos_folds']}/{len(r['fold_deltas'])}    {r['full']['profit_factor']:.2f}  "
              f"{r['full']['maxdd']:+.3f}")
    adopted = [r for r in rows if r["adopt"]]
    print(f"\nADOPTED: {[r['name'] for r in adopted] or 'NONE pass the double gate'}")


if __name__ == "__main__":
    asyncio.run(main())
