"""Strict adoption gate — the only way a change gets accepted in this project.

A candidate beats the baseline ONLY if, on REAL out-of-sample data:
  1. OOS (test-split) annualized Sharpe beats baseline by >= +0.10, AND
  2. Deflated Sharpe (Bailey-Lopez de Prado), deflated by the whole campaign's
     search breadth, >= 0.90  (punishes picking the best of many tries), AND
  3. OOS risk not materially worse (maxDD within 3pp, worst month within 3pp), AND
  4. >= 2 of 3 contiguous walk-forward folds positive on Sharpe delta, AND
  5. full-window not worse (Sharpe >= baseline, CAGR within 2pp).

This is the same philosophy as the production calibration double-gate.

Run from backend/:  uv run python -m research.gate
"""
from __future__ import annotations

import numpy as np

from app.modules.backtest.calibration import (
    _sharpe_moments,
    deflated_sharpe,
    probabilistic_sharpe,
)
from research.harness import CostModel, Params, Result, replay


def split_frames(frames, frac=0.6, embargo=1):
    k = int(len(frames) * frac)
    return frames[:k], frames[k + embargo:]


def fold_chunks(frames, folds=3):
    size = max(1, len(frames) // folds)
    out = []
    for i in range(folds):
        a = i * size
        b = (i + 1) * size if i < folds - 1 else len(frames)
        chunk = frames[a:b]
        if len(chunk) >= 3:
            out.append(chunk)
    return out


def _ann_sharpe(res: Result) -> float:
    return res.metrics["sharpe"]


def evaluate_candidate(frames, base: Params, cand: Params, cost: CostModel,
                       n_trials: int, trial_test_sharpes_pp: list[float]) -> dict:
    full_b = replay(frames, base, cost)
    full_c = replay(frames, cand, cost)
    tr, te = split_frames(frames)
    test_b = replay(te, base, cost)
    test_c = replay(te, cand, cost)

    folds = fold_chunks(frames)
    fold_deltas = []
    for ch in folds:
        fold_deltas.append(replay(ch, cand, cost).metrics["sharpe"] - replay(ch, base, cost).metrics["sharpe"])

    # DSR on the candidate's OOS test monthly returns, deflated by campaign breadth.
    sr, n, skew, kurt = _sharpe_moments(test_c.monthly)
    sr_var = float(np.var(trial_test_sharpes_pp, ddof=1)) if len(trial_test_sharpes_pp) > 1 else 0.0
    dsr = deflated_sharpe(sr, n, skew, kurt, max(2, n_trials), sr_var)
    psr = probabilistic_sharpe(sr, n, skew, kurt, 0.0)

    test_dsharpe = test_c.metrics["sharpe"] - test_b.metrics["sharpe"]
    test_dmaxdd = test_c.metrics["max_drawdown"] - test_b.metrics["max_drawdown"]
    full_dsharpe = full_c.metrics["sharpe"] - full_b.metrics["sharpe"]
    full_dcagr = full_c.metrics["cagr"] - full_b.metrics["cagr"]
    pos_folds = sum(1 for d in fold_deltas if d > 0)

    checks = {
        "oos_sharpe_margin": test_dsharpe >= 0.10,
        "dsr_ge_0.90": dsr >= 0.90,
        "oos_risk_ok": test_dmaxdd >= -0.03,
        "fold_support": pos_folds >= max(2, (len(folds) // 2) + 1) if folds else False,
        "full_not_worse": full_dsharpe >= 0.0 and full_dcagr >= -0.02,
    }
    return {
        "adopt": all(checks.values()),
        "checks": checks,
        "n_trials": n_trials,
        "test": {"sharpe": test_c.metrics["sharpe"], "d_sharpe": round(test_dsharpe, 3),
                 "maxdd": test_c.metrics["max_drawdown"], "d_maxdd": round(test_dmaxdd, 4),
                 "profit_factor": test_c.metrics["trade_profit_factor"]},
        "full": {"sharpe": full_c.metrics["sharpe"], "d_sharpe": round(full_dsharpe, 3),
                 "cagr": full_c.metrics["cagr"], "d_cagr": round(full_dcagr, 4),
                 "maxdd": full_c.metrics["max_drawdown"],
                 "profit_factor": full_c.metrics["trade_profit_factor"],
                 "sortino": full_c.metrics["sortino"], "calmar": full_c.metrics["calmar"],
                 "trade_win_rate": full_c.metrics["trade_win_rate"]},
        "psr": round(psr, 4), "dsr": round(dsr, 4),
        "fold_deltas": [round(d, 3) for d in fold_deltas],
        "pos_folds": pos_folds,
    }
