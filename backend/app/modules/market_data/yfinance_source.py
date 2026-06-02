"""yfinance adapter. The only place that knows Yahoo ticker conventions."""
from __future__ import annotations

import pandas as pd
import yfinance as yf


def yahoo_ticker(symbol: str) -> str:
    if symbol == "XU100":
        return "XU100.IS"
    if symbol == "USDTRY":
        return "USDTRY=X"
    return f"{symbol}.IS"


def _normalize(raw: pd.DataFrame) -> pd.DataFrame:
    if raw is None or raw.empty:
        return pd.DataFrame()
    df = raw.copy()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.rename(
        columns={
            "Open": "open",
            "High": "high",
            "Low": "low",
            "Close": "close",
            "Adj Close": "adj_close",
            "Volume": "volume",
        }
    )
    if "adj_close" not in df.columns:
        df["adj_close"] = df["close"]
    cols = ["open", "high", "low", "close", "adj_close", "volume"]
    df = df[[c for c in cols if c in df.columns]].dropna(how="all")
    df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
    df = df[~df.index.duplicated(keep="last")]
    return df.dropna(subset=["close"])


def fetch_ohlcv(symbol: str, period: str = "5y") -> pd.DataFrame:
    raw = yf.download(
        yahoo_ticker(symbol),
        period=period,
        interval="1d",
        auto_adjust=False,
        progress=False,
        threads=False,
    )
    return _normalize(raw)


def _fast_info_value(fi, *keys: str) -> float | None:
    """fast_info is dict-like in some yfinance versions, attribute-like in others."""
    for k in keys:
        for getter in (lambda kk: fi[kk], lambda kk: getattr(fi, kk)):
            try:
                v = getter(k)
                if v is not None and float(v) > 0:
                    return float(v)
            except Exception:  # noqa: BLE001
                continue
    return None


def fetch_quote(symbol: str) -> dict | None:
    """Latest price for one symbol: intraday last (fast_info) when available,
    else the most recent daily close, plus the previous close → change vs prev.
    Returns None on total failure (network/unknown ticker)."""
    yt = yahoo_ticker(symbol)
    last: float | None = None
    prev: float | None = None
    ts: str | None = None
    source = "intraday"

    try:
        fi = yf.Ticker(yt).fast_info
        last = _fast_info_value(fi, "lastPrice", "last_price")
        prev = _fast_info_value(fi, "previousClose", "previous_close")
    except Exception:  # noqa: BLE001
        last = prev = None

    if last is None or prev is None:
        # Robust fallback: last two daily closes.
        try:
            df = fetch_ohlcv(symbol, period="5d")
            if not df.empty:
                last = last or float(df["close"].iloc[-1])
                if prev is None and len(df) >= 2:
                    prev = float(df["close"].iloc[-2])
                ts = str(df.index[-1].date())
                source = "daily_close"
        except Exception:  # noqa: BLE001
            pass

    if last is None:
        return None
    change_pct = (last / prev - 1.0) if prev and prev > 0 else None
    return {
        "symbol": symbol,
        "price": round(last, 4),
        "previous_close": round(prev, 4) if prev else None,
        "change_abs": round(last - prev, 4) if prev else None,
        "change_pct": round(change_pct, 6) if change_pct is not None else None,
        "ts": ts,
        "source": source,
    }
