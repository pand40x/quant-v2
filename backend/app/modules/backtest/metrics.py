"""Backtest performance metrics from a monthly return series. Honest, standard."""
from __future__ import annotations

import math

import numpy as np


def metrics_from_monthly(monthly: list[float], years: float) -> dict[str, float]:
    arr = np.asarray(monthly, dtype=float)
    n = len(arr)
    eq = float(np.prod(1.0 + arr)) if n else 1.0
    total_return = eq - 1.0
    cagr = eq ** (1.0 / years) - 1.0 if eq > 0 and years > 0 else -1.0

    std_m = float(arr.std(ddof=1)) if n > 1 else 0.0
    mean_m = float(arr.mean()) if n else 0.0
    vol_ann = std_m * math.sqrt(12)
    sharpe = (mean_m / std_m) * math.sqrt(12) if std_m > 0 else 0.0

    curve = np.cumprod(1.0 + arr) if n else np.array([1.0])
    roll_max = np.maximum.accumulate(curve)
    max_dd = float((curve / roll_max - 1.0).min()) if n else 0.0
    win_rate = float((arr > 0).mean()) if n else 0.0

    return {
        "total_return": round(total_return, 4),
        "cagr": round(cagr, 4),
        "vol_annual": round(vol_ann, 4),
        "sharpe": round(sharpe, 3),
        "max_drawdown": round(max_dd, 4),
        "win_rate": round(win_rate, 3),
        "n_periods": float(n),
        "final_equity": round(eq, 4),
    }


def beta_alpha(port: list[float], bench: list[float]) -> dict[str, float]:
    p = np.asarray(port, dtype=float)
    b = np.asarray(bench, dtype=float)
    if len(p) < 2 or b.var() == 0:
        return {"beta": 0.0, "alpha_annual": 0.0}
    beta = float(np.cov(p, b, ddof=1)[0, 1] / b.var(ddof=1))
    alpha_m = float(p.mean() - beta * b.mean())
    alpha_ann = (1.0 + alpha_m) ** 12 - 1.0
    return {"beta": round(beta, 3), "alpha_annual": round(alpha_ann, 4)}
