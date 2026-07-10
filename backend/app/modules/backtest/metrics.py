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

    # Leading 1.0 = starting capital; without it a drawdown that begins in
    # period 1 is measured from the already-fallen level ([-0.20, +0.30]
    # would report max_dd = 0.0 instead of -0.20).
    curve = np.concatenate(([1.0], np.cumprod(1.0 + arr))) if n else np.array([1.0])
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


def sortino_calmar(monthly: list[float], years: float) -> dict[str, float]:
    """Downside-risk-adjusted metrics from a monthly return series.

    Sortino: mean / downside-deviation (only sub-zero months penalized), annualized.
    Calmar: CAGR / |max drawdown| — return per unit of worst peak-to-trough pain.
    """
    arr = np.asarray(monthly, dtype=float)
    n = len(arr)
    if n == 0:
        return {"sortino": 0.0, "calmar": 0.0, "downside_dev_annual": 0.0}
    mean_m = float(arr.mean())
    # MAR=0 downside deviation: positive months contribute zero, but remain in
    # the observation count. Averaging only negative months is a different,
    # sample-dependent denominator and misstates the standard Sortino ratio.
    downside = np.minimum(arr, 0.0)
    dd_m = float(np.sqrt((downside**2).mean()))
    dd_ann = dd_m * math.sqrt(12)
    sortino = (mean_m / dd_m) * math.sqrt(12) if dd_m > 0 else 0.0

    eq = float(np.prod(1.0 + arr))
    cagr = eq ** (1.0 / years) - 1.0 if eq > 0 and years > 0 else -1.0
    curve = np.concatenate(([1.0], np.cumprod(1.0 + arr)))  # see metrics_from_monthly
    roll_max = np.maximum.accumulate(curve)
    max_dd = float((curve / roll_max - 1.0).min())
    calmar = (cagr / abs(max_dd)) if max_dd < 0 else 0.0
    return {
        "sortino": round(sortino, 3),
        "calmar": round(calmar, 3),
        "downside_dev_annual": round(dd_ann, 4),
    }


def trade_stats(trade_returns: list[float]) -> dict[str, float]:
    """Trade-level statistics from per-position net returns (one entry per held name
    per period). This is the profit/loss accounting the task ranks first.

    profit_factor = Σ(winning trade returns) / |Σ(losing trade returns)|
    expectancy    = mean per-trade return = win_rate·avg_win − loss_rate·|avg_loss|
    payoff_ratio  = avg_win / |avg_loss|
    """
    arr = np.asarray(trade_returns, dtype=float)
    n = int(len(arr))
    if n == 0:
        return {
            "n_trades": 0.0, "profit_factor": 0.0, "win_rate": 0.0, "expectancy": 0.0,
            "payoff_ratio": 0.0, "avg_win": 0.0, "avg_loss": 0.0,
            "gross_profit": 0.0, "gross_loss": 0.0, "best_trade": 0.0, "worst_trade": 0.0,
        }
    wins = arr[arr > 0.0]
    losses = arr[arr < 0.0]
    gross_profit = float(wins.sum())
    gross_loss = float(-losses.sum())  # positive magnitude
    if gross_loss > 0:
        profit_factor = gross_profit / gross_loss
    else:
        profit_factor = float("inf") if gross_profit > 0 else 0.0
    avg_win = float(wins.mean()) if len(wins) else 0.0
    avg_loss = float(losses.mean()) if len(losses) else 0.0  # negative
    payoff = (avg_win / abs(avg_loss)) if avg_loss < 0 else 0.0
    return {
        "n_trades": float(n),
        "profit_factor": round(profit_factor, 3) if math.isfinite(profit_factor) else profit_factor,
        "win_rate": round(float((arr > 0.0).mean()), 3),
        "expectancy": round(float(arr.mean()), 5),
        "payoff_ratio": round(payoff, 3),
        "avg_win": round(avg_win, 5),
        "avg_loss": round(avg_loss, 5),
        "gross_profit": round(gross_profit, 4),
        "gross_loss": round(gross_loss, 4),
        "best_trade": round(float(arr.max()), 4),
        "worst_trade": round(float(arr.min()), 4),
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
