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
