"""Shared, pure indicator primitives. No I/O. Reused across all algorithms."""
from __future__ import annotations

import numpy as np
import pandas as pd


def score_high(v: float, lo: float, hi: float) -> float:
    """Linear map lo->0, hi->100, clamped to [0,100]. Higher input = better."""
    if not np.isfinite(v) or not np.isfinite(lo) or not np.isfinite(hi):
        return float("nan")
    if hi == lo:
        return 0.0
    return float(np.clip((v - lo) / (hi - lo) * 100.0, 0.0, 100.0))


def score_low(v: float, lo: float, hi: float) -> float:
    """Inverse of score_high. Lower input = better."""
    return 100.0 - score_high(v, lo, hi)


def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def rsi(series: pd.Series, period: int = 14) -> float:
    delta = series.diff().dropna()
    if len(delta) < period:
        return float("nan")
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False).mean().iloc[-1]
    avg_loss = loss.ewm(alpha=1 / period, adjust=False).mean().iloc[-1]
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return float(100.0 - 100.0 / (1.0 + rs))


def atr(df: pd.DataFrame, period: int = 14) -> float:
    """Wilder ATR on the most recent bar."""
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)
    if len(tr.dropna()) < period:
        return float("nan")
    return float(tr.ewm(alpha=1 / period, adjust=False).mean().iloc[-1])


def adx(df: pd.DataFrame, period: int = 14) -> float:
    high, low, close = df["high"], df["low"], df["close"]
    up = high.diff()
    down = -low.diff()
    plus_dm = ((up > down) & (up > 0)) * up
    minus_dm = ((down > up) & (down > 0)) * down
    prev_close = close.shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)
    atr_s = tr.ewm(alpha=1 / period, adjust=False).mean()
    plus_di = 100 * plus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr_s
    minus_di = 100 * minus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr_s
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    adx_s = dx.ewm(alpha=1 / period, adjust=False).mean()
    val = adx_s.iloc[-1]
    return float(val) if pd.notna(val) else float("nan")


def relative_strength(stock: pd.Series, bench: pd.Series, window: int) -> float:
    """1.0 = moved exactly with the index over `window`. >1 = outperformed."""
    # Compare identical calendar endpoints. Independent positional lookbacks
    # turn one missing stock/benchmark bar into a spurious relative return.
    aligned = pd.concat(
        [stock.rename("stock"), bench.rename("benchmark")], axis=1, join="inner"
    ).dropna()
    if len(aligned) <= window:
        return float("nan")
    sr = aligned["stock"].iloc[-1] / aligned["stock"].iloc[-1 - window]
    br = aligned["benchmark"].iloc[-1] / aligned["benchmark"].iloc[-1 - window]
    if br == 0:
        return float("nan")
    return float(sr / br)


def adjusted_ohlc(df: pd.DataFrame) -> pd.DataFrame:
    """Put raw OHLC on the same total-return basis as ``adj_close``.

    yfinance with ``auto_adjust=False`` supplies raw OHLC and an adjusted close.
    Indicators that mix the two bases leak the current-vintage adjustment factor
    into historical ATR/ADX. Volume intentionally stays on its stored share basis.
    """
    required = {"open", "high", "low", "close", "adj_close"}
    if not required.issubset(df.columns):
        return df.copy()
    out = df.copy()
    factor = (out["adj_close"] / out["close"]).replace([np.inf, -np.inf], np.nan)
    factor = factor.where(factor > 0).ffill().bfill().fillna(1.0)
    for column in ("open", "high", "low", "close"):
        out[column] = out[column] * factor
    return out


def r2_log_price(series: pd.Series, window: int) -> float:
    s = np.log(series.dropna().tail(window).values)
    if len(s) < window:
        return float("nan")
    x = np.arange(len(s))
    corr = np.corrcoef(x, s)[0, 1]
    return float(corr**2)


def max_drawdown(series: pd.Series) -> float:
    s = series.dropna()
    if s.empty:
        return float("nan")
    roll_max = s.cummax()
    dd = (s / roll_max) - 1.0
    return float(dd.min())


def pct_return(series: pd.Series, window: int) -> float:
    s = series.dropna()
    if len(s) <= window:
        return float("nan")
    return float(s.iloc[-1] / s.iloc[-1 - window] - 1.0)


def monthly_resample(adj_close: pd.Series) -> pd.Series:
    """Business month-end series for momentum factors — COMPLETED months only.

    The trailing resample bucket covers the in-progress month; keeping it
    silently turns 12-1 momentum into 12-0 at month-start rebalances (the
    skip month — short-term reversal — is the whole point of the factor).
    Edge case: when a month's last trade predates the BME label (holiday),
    that complete month is also dropped and the skip spans ~1 month + a few
    days — far closer to the definition than the 1-day skip this prevents.
    """
    m = adj_close.resample("BME").last().dropna()
    if len(m) and adj_close.index[-1] < m.index[-1]:
        m = m.iloc[:-1]
    return m
