"""Phase 5/6 campaign #2 — workflow-proposed sizing/selection/signal refinements.

Tests (instant, cached frames): reallocate-to-residual (#4), cluster-shrink sizing
(#7), confirmation-floor selection (#8), cross-sectional orthogonalization (#9),
conviction-tier sizing (#10), vol-taper exposure (#6), and combos with drop_accel.

Run from backend/:  uv run python -m research.campaign2
"""
from __future__ import annotations

import asyncio
import copy
import json
from dataclasses import replace
from pathlib import Path

import numpy as np

from app.modules.backtest.calibration import ALGO_IDS, DEFAULT_W, _sharpe_moments
from research.campaign1 import COST, drop
from research.gate import evaluate_candidate, split_frames
from research.harness import Params, get_frames, replay

OUT = Path(__file__).resolve().parent / "out"
IDX = {a: i for i, a in enumerate(ALGO_IDS)}


def _xs_rank(v: np.ndarray) -> np.ndarray:
    """Cross-sectional percentile rank to [0,100] over non-NaN entries."""
    out = np.full(v.shape, np.nan)
    m = ~np.isnan(v)
    if m.sum() < 3:
        return out
    order = np.argsort(np.argsort(v[m]))
    out[m] = order / (m.sum() - 1) * 100.0
    return out


def orthogonalize_frames(frames, target_algos, ref_algo="momentum_12_1"):
    """Replace each target factor column with its cross-sectional residual-rank after
    OLS-regressing on the reference factor (that month only). Look-ahead-safe."""
    ref = IDX[ref_algo]
    tcols = [IDX[a] for a in target_algos]
    new = []
    for f in frames:
        S = f.scores.copy()
        x = S[:, ref]
        for c in tcols:
            y = S[:, c]
            m = ~np.isnan(x) & ~np.isnan(y)
            if m.sum() < 5:
                continue
            xm, ym = x[m], y[m]
            b = np.cov(xm, ym, ddof=1)[0, 1] / np.var(xm, ddof=1) if np.var(xm) > 0 else 0.0
            a = ym.mean() - b * xm.mean()
            resid = np.full(y.shape, np.nan)
            resid[m] = ym - (a + b * xm)
            S[:, c] = _xs_rank(resid)
        new.append(replace(f, scores=S))
    return new


def reallocate(src, dst, amount=None):
    """Move weight from src factors to dst factor."""
    w = np.array(DEFAULT_W, dtype=float)
    moved = 0.0
    for s in src:
        moved += w[IDX[s]]
        w[IDX[s]] = 0.0
    w[IDX[dst]] += moved
    return tuple(float(x) for x in w)


async def main():
    frames = await get_frames()
    base = Params()
    da = drop("momentum_acceleration")

    # candidates: (name, frames_to_use, params)
    cands = []
    cands.append(("reallocate_to_residual", frames, Params(weights=reallocate(
        ["mean_reversion_rsi", "short_momentum_3_1"], "residual_momentum"))))
    cands.append(("drop_accel+realloc_resid", frames, Params(weights=reallocate(
        ["momentum_acceleration", "mean_reversion_rsi", "short_momentum_3_1"], "residual_momentum"))))
    cands.append(("cluster_shrink", frames, Params(position_sizing="invvol_cluster", single_name_cap=2/12)))
    cands.append(("conviction_tier", frames, Params(position_sizing="conviction", single_name_cap=2/12)))
    cands.append(("confirm_floor_3", frames, Params(confirm_floor=3)))
    cands.append(("confirm_floor_2", frames, Params(confirm_floor=2)))
    cands.append(("vol_taper", frames, Params(vol_taper=True)))
    cands.append(("score_invvol_cap", frames, Params(position_sizing="score_invvol", single_name_cap=2/12)))
    # #9 orthogonalize accel + sector_rot vs momentum_12_1
    ortho = orthogonalize_frames(frames, ["momentum_acceleration", "sector_rotation_short"])
    cands.append(("orthogonalize_both", ortho, base))
    ortho_accel = orthogonalize_frames(frames, ["momentum_acceleration"])
    cands.append(("orthogonalize_accel", ortho_accel, base))
    # combos on the adopted drop_accel
    cands.append(("drop_accel+cluster", frames, Params(weights=da, position_sizing="invvol_cluster", single_name_cap=2/12)))
    cands.append(("drop_accel+conviction", frames, Params(weights=da, position_sizing="conviction", single_name_cap=2/12)))
    cands.append(("drop_accel+confirm3", frames, Params(weights=da, confirm_floor=3)))

    # baseline reference
    bf = replay(frames, base, COST).metrics
    print(f"BASELINE full: sharpe {bf['sharpe']} cagr {bf['cagr']} maxdd {bf['max_drawdown']} "
          f"sortino {bf['sortino']} calmar {bf['calmar']} PF {bf['trade_profit_factor']}")

    # DSR trial distribution (OOS test per-period sharpe of each candidate)
    trial_pp = []
    for _, fr, p in cands:
        _, te = split_frames(fr)
        sr, *_ = _sharpe_moments(replay(te, p, COST).monthly)
        trial_pp.append(sr)
    n_trials = len(cands)

    rows = []
    for name, fr, p in cands:
        # gate uses the candidate's own frames for both base and cand to isolate the lever;
        # for frame-transform candidates, baseline must be on the SAME (transformed) frames.
        base_for = base
        r = evaluate_candidate(fr, base_for, p, COST, n_trials, trial_pp)
        m = replay(fr, p, COST).metrics
        rows.append({"name": name, "adopt": r["adopt"], "checks": r["checks"],
                     "test_dSharpe": r["test"]["d_sharpe"], "full_dSharpe": r["full"]["d_sharpe"],
                     "full_dCagr": r["full"]["d_cagr"], "dsr": r["dsr"], "pos_folds": r["pos_folds"],
                     "n_folds": len(r["fold_deltas"]),
                     "sharpe": m["sharpe"], "sortino": m["sortino"], "calmar": m["calmar"],
                     "cagr": m["cagr"], "maxdd": m["max_drawdown"], "pf": m["trade_profit_factor"]})

    rows.sort(key=lambda r: (r["adopt"], r["full_dSharpe"]), reverse=True)
    with open(OUT / "campaign2.json", "w") as fh:
        json.dump({"baseline": bf, "results": rows}, fh, indent=2, default=str)

    print(f"\n{'candidate':26s} {'adopt':5s} {'tΔSh':6s} {'fΔSh':6s} {'fΔcagr':7s} {'dsr':5s} "
          f"{'folds':6s} {'sortino':7s} {'calmar':6s} {'PF':5s} {'maxdd':7s}")
    for r in rows:
        print(f"{r['name']:26s} {str(r['adopt']):5s} {r['test_dSharpe']:+.2f}  {r['full_dSharpe']:+.2f}  "
              f"{r['full_dCagr']:+.3f}  {r['dsr']:.2f}  {r['pos_folds']}/{r['n_folds']}    "
              f"{r['sortino']:6.2f}  {r['calmar']:5.2f}  {r['pf']:.2f}  {r['maxdd']:+.3f}")
    print(f"\nADOPTED: {[r['name'] for r in rows if r['adopt']] or 'NONE'}")


if __name__ == "__main__":
    asyncio.run(main())
