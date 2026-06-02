from __future__ import annotations

from datetime import datetime

import pandas as pd
from pymongo import UpdateOne

from app.modules.market_data.models import PriceBar

BENCHMARK = "XU100"
FX = "USDTRY"


async def write_bars(symbol: str, df: pd.DataFrame, flags_by_ts: dict | None = None) -> int:
    """Bulk-upsert a price DataFrame (indexed by date, OHLCV+adj_close columns)."""
    if df is None or df.empty:
        return 0
    col = PriceBar.get_pymongo_collection()
    ops = []
    for ts, row in df.iterrows():
        ts = pd.Timestamp(ts).to_pydatetime()
        doc = {
            "symbol": symbol,
            "ts": ts,
            "open": float(row["open"]),
            "high": float(row["high"]),
            "low": float(row["low"]),
            "close": float(row["close"]),
            "adj_close": float(row["adj_close"]),
            "volume": float(row["volume"]),
            "flags": (flags_by_ts or {}).get(ts, []),
        }
        ops.append(UpdateOne({"symbol": symbol, "ts": ts}, {"$set": doc}, upsert=True))
    if ops:
        await col.bulk_write(ops, ordered=False)
    return len(ops)


async def load_series(symbol: str, start: datetime | None = None) -> pd.DataFrame:
    q: dict = {"symbol": symbol}
    if start:
        q["ts"] = {"$gte": start}
    cur = PriceBar.get_pymongo_collection().find(q).sort("ts", 1)
    rows = await cur.to_list(length=None)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows).set_index("ts")
    return df[["open", "high", "low", "close", "adj_close", "volume"]].sort_index()


async def load_panel(symbols: list[str], start: datetime | None = None) -> dict[str, pd.DataFrame]:
    panel: dict[str, pd.DataFrame] = {}
    for sym in symbols:
        df = await load_series(sym, start)
        if not df.empty:
            panel[sym] = df
    return panel


async def known_symbols() -> list[str]:
    return sorted(await PriceBar.get_pymongo_collection().distinct("symbol"))
