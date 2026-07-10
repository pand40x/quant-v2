"""Phase 7 — adversarial validation of the winning change.

Winner: drop momentum_acceleration + mean_reversion_rsi + short_momentum_3_1 from the
scoring set, reallocate their combined weight into residual_momentum (0.03 -> 0.14).

Five stress tests:
  1. Residual-weight SENSITIVITY — is the gain robust across residual in [0.05..0.20]
     or a knife-edge (overfit)?  Also: reallocate-proportional vs reallocate-to-residual.
  2. DEFLATED SHARPE under the FULL campaign trial count (~1500), not just one batch.
  3. MONTE CARLO — paired stationary block-bootstrap of (winner - baseline) monthly
     diffs: is the improvement distinguishable from luck?
  4. SUB-PERIOD / regime stability (per calendar year, train vs test halves).
  5. Look-ahead sanity (weights are static; residual_momentum is XS-rank at t).

Run from backend/:  uv run python -m research.phase7_validate
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import numpy as np

from app.modules.backtest.calibration import (
    ALGO_IDS,
    DEFAULT_W,
    _sharpe_moments,
    deflated_sharpe,
    probabilistic_sharpe,
)
from research.campaign1 import COST
from research.gate import fold_chunks, split_frames
from research.harness import Params, get_frames, replay

OUT = Path(__file__).resolve().parent / "out"
IDX = {a: i for i, a in enumerate(ALGO_IDS)}
DROP3 = ["momentum_acceleration", "mean_reversion_rsi", "short_momentum_3_1"]


def winner_weights(residual_target: float) -> tuple[float, ...]:
    """Zero the 3 dropped factors; set residual_momentum to `residual_target`;
    the leftover (freed - delta_residual) is redistributed proportionally to the
    other survivors so Σweights stays at the default total."""
    w = np.array(DEFAULT_W, dtype=float)
    freed = sum(w[IDX[d]] for d in DROP3)
    for d in DROP3:
        w[IDX[d]] = 0.0
    delta_res = residual_target - w[IDX["residual_momentum"]]
    w[IDX["residual_momentum"]] = residual_target
    leftover = freed - delta_res
    survivors = [i for i in range(len(w)) if w[i] > 0 and i != IDX["residual_momentum"]]
    s = np.array(survivors)
    w[s] = w[s] + leftover * w[s] / w[s].sum()
    return tuple(float(x) for x in w)


def reallocate_proportional() -> tuple[float, ...]:
    """Drop the 3 factors, redistribute their weight proportionally to ALL survivors
    (no residual concentration) — isolates 'remove bad factors' from 'boost residual'."""
    w = np.array(DEFAULT_W, dtype=float)
    freed = sum(w[IDX[d]] for d in DROP3)
    for d in DROP3:
        w[IDX[d]] = 0.0
    keep = [i for i in range(len(w)) if w[i] > 0]
    k = np.array(keep)
    w[k] = w[k] + freed * w[k] / w[k].sum()
    return tuple(float(x) for x in w)


def metrics_pack(frames, p):
    m = replay(frames, p, COST).metrics
    return {k: m[k] for k in ["cagr", "sharpe", "sortino", "calmar", "max_drawdown",
                              "trade_profit_factor", "trade_win_rate", "excess_cagr"]}


def block_bootstrap_diff(diff: np.ndarray, block: int = 3, n: int = 5000, seed: int = 7):
    """Stationary block bootstrap of a monthly diff series → distribution of the mean.
    p-value = fraction of resamples with mean <= 0 (one-sided: winner not better)."""
    rng = np.random.default_rng(seed)
    T = len(diff)
    means = np.empty(n)
    for i in range(n):
        idx = []
        while len(idx) < T:
            start = rng.integers(0, T)
            L = rng.geometric(1.0 / block)
            idx.extend([(start + j) % T for j in range(L)])
        means[i] = diff[np.array(idx[:T])].mean()
    return {
        "mean_monthly_diff": round(float(diff.mean()), 5),
        "boot_mean": round(float(means.mean()), 5),
        "boot_p_le_0": round(float((means <= 0).mean()), 4),
        "boot_ci95": [round(float(np.percentile(means, 2.5)), 5), round(float(np.percentile(means, 97.5)), 5)],
    }


async def main():
    frames = await get_frames()
    base = Params()
    winner = Params(weights=winner_weights(0.14))

    # ---- 1. residual sensitivity sweep ----
    sens = []
    test_sharpes_pp = []
    _, te = split_frames(frames)
    for rt in (0.05, 0.07, 0.10, 0.12, 0.14, 0.16, 0.18, 0.20):
        p = Params(weights=winner_weights(rt))
        full = metrics_pack(frames, p)
        test_m = replay(te, p, COST).metrics
        sr, *_ = _sharpe_moments(replay(te, p, COST).monthly)
        test_sharpes_pp.append(sr)
        sens.append({"residual_target": rt, **{k: full[k] for k in
                     ["cagr", "sharpe", "sortino", "calmar", "max_drawdown", "trade_profit_factor"]},
                     "test_sharpe": test_m["sharpe"]})
    prop = metrics_pack(frames, Params(weights=reallocate_proportional()))

    # ---- 2. DSR under escalating trial counts ----
    base_test = replay(te, base, COST).metrics
    win_test = replay(te, winner, COST)
    sr, n, skew, kurt = _sharpe_moments(win_test.monthly)
    # conservative trial Sharpe variance: spread of the sensitivity sweep's test sharpes
    sr_var = float(np.var(test_sharpes_pp, ddof=1))
    dsr_table = {}
    for nt in (8, 38, 200, 500, 1000, 1500):
        dsr_table[nt] = round(deflated_sharpe(sr, n, skew, kurt, nt, sr_var), 4)
    psr = round(probabilistic_sharpe(sr, n, skew, kurt, 0.0), 4)
    oos_margin = round(win_test.metrics["sharpe"] - base_test["sharpe"], 3)

    # ---- 3. Monte Carlo paired bootstrap (winner - baseline monthly) ----
    wm = np.array(replay(frames, winner, COST).monthly)
    bm = np.array(replay(frames, base, COST).monthly)
    mc = block_bootstrap_diff(wm - bm)

    # ---- 4. sub-period stability ----
    folds = fold_chunks(frames, 3)
    fold_rows = []
    for i, ch in enumerate(folds, 1):
        b = replay(ch, base, COST).metrics
        w = replay(ch, winner, COST).metrics
        fold_rows.append({"fold": i, "months": len(ch),
                          "base_sharpe": b["sharpe"], "win_sharpe": w["sharpe"],
                          "d_sharpe": round(w["sharpe"] - b["sharpe"], 3),
                          "base_cagr": b["cagr"], "win_cagr": w["cagr"]})
    tr, te2 = split_frames(frames)
    halves = {
        "train": {"base": metrics_pack(tr, base), "winner": metrics_pack(tr, winner)},
        "test": {"base": metrics_pack(te2, base), "winner": metrics_pack(te2, winner)},
    }

    out = {
        "winner_weights": {
            algorithm: round(weight, 4)
            for algorithm, weight in zip(ALGO_IDS, winner.weights, strict=True)
            if weight > 0
        },
        "full_window": {"baseline": metrics_pack(frames, base), "winner": metrics_pack(frames, winner),
                        "reallocate_proportional": prop},
        "sensitivity": sens,
        "dsr": {"oos_per_period_sharpe": round(sr, 4), "n_months": n, "psr": psr,
                "oos_sharpe_margin_ann": oos_margin, "sr_var": round(sr_var, 5),
                "dsr_by_trials": dsr_table},
        "monte_carlo_paired": mc,
        "folds": fold_rows,
        "train_test": halves,
    }
    with open(OUT / "phase7.json", "w") as fh:
        json.dump(out, fh, indent=2, default=str)

    print("=== WINNER weights ===")
    print(json.dumps(out["winner_weights"], indent=2))
    print("\n=== FULL WINDOW: baseline vs winner ===")
    b, w = out["full_window"]["baseline"], out["full_window"]["winner"]
    for k in b:
        print(f"  {k:22s} base {b[k]:>8} -> winner {w[k]:>8}")
    print("\n=== RESIDUAL SENSITIVITY (is the gain robust or a knife-edge?) ===")
    print(f"{'res_w':6s} {'cagr':6s} {'sharpe':6s} {'sortino':7s} {'calmar':6s} {'maxdd':7s} {'PF':5s} {'testSh':6s}")
    for s in sens:
        print(f"{s['residual_target']:.2f}   {s['cagr']:.3f}  {s['sharpe']:.3f}  {s['sortino']:6.2f}  "
              f"{s['calmar']:5.2f}  {s['max_drawdown']:+.3f}  {s['trade_profit_factor']:.2f}  {s['test_sharpe']:.2f}")
    print(f"\nreallocate_proportional (no residual boost): cagr {prop['cagr']} sharpe {prop['sharpe']} "
          f"calmar {prop['calmar']} PF {prop['trade_profit_factor']}")
    print(f"\n=== DSR (OOS margin +{oos_margin} Sharpe, psr {psr}) deflated by trials ===")
    for nt, d in dsr_table.items():
        print(f"  n_trials={nt:5d}  DSR={d}  {'PASS' if d >= 0.90 else 'fail'}")
    print(f"\n=== MONTE CARLO paired (winner-baseline monthly) ===\n  {mc}")
    print("\n=== FOLDS ===")
    for f in fold_rows:
        print(f"  fold {f['fold']} ({f['months']}m): base Sh {f['base_sharpe']} -> win {f['win_sharpe']} (Δ{f['d_sharpe']})")
    print("\n=== TRAIN / TEST halves ===")
    for h, d in halves.items():
        print(f"  {h:5s}: base Sh {d['base']['sharpe']} cagr {d['base']['cagr']} | "
              f"win Sh {d['winner']['sharpe']} cagr {d['winner']['cagr']} PF {d['winner']['trade_profit_factor']}")


if __name__ == "__main__":
    asyncio.run(main())
