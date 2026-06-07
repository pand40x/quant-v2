"""Detect & back-adjust unadjusted corporate actions in a price series.

BIST enforces ±%10–20 daily price limits, so ANY single-day adj_close ratio outside
[0.5, 2.0] is definitionally a corporate action (split / bonus "bedelsiz" / reverse
split) or a data artifact — never a real return. yfinance occasionally fails to
back-adjust BIST corporate actions (e.g. CCOLA 2024-08-01 ~10.8× bonus: 814.94→75.40),
injecting a fake ±90% return that corrupts momentum factors AND the backtest. This
module makes the series continuous by back-adjusting the older bars (standard split
adjustment). Pure / DB-free; the orchestration lives in ingest.py.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# Single-day adj_close ratio outside this band ⇒ corporate action (BIST-impossible move).
ARTIFACT_LO = 0.5
ARTIFACT_HI = 2.0
# The new level must persist (median of the next N closes stays on the new side),
# else the jump is a transient bad tick — not a corporate action — and is left alone.
_PERSIST_WINDOW = 5


def detect_events(
    adj_close: pd.Series, lo: float = ARTIFACT_LO, hi: float = ARTIFACT_HI
) -> list[dict]:
    """Persistent corporate-action days: [{'date': ts, 'ratio': r}, ...]."""
    vals = adj_close.to_numpy(dtype=float)
    n = len(vals)
    events: list[dict] = []
    for i in range(1, n):
        prev = vals[i - 1]
        if not prev or prev <= 0:
            continue
        r = vals[i] / prev
        if r < lo or r > hi:
            window = vals[i + 1 : i + 1 + _PERSIST_WINDOW]
            if len(window) and vals[i]:
                ratio_after = float(np.median(window)) / vals[i]
                if ratio_after < lo or ratio_after > hi:
                    continue  # forward: level reverted → transient spike, not a corp action
            if i >= 2 and vals[i - 2] > 0:
                r_prev = vals[i - 1] / vals[i - 2]
                if (r < lo and r_prev > hi) or (r > hi and r_prev < lo):
                    continue  # backward: this move just reverts a one-bar spike at i-1
            events.append({"date": adj_close.index[i], "ratio": float(r)})
    return events


def back_adjust(
    df: pd.DataFrame, lo: float = ARTIFACT_LO, hi: float = ARTIFACT_HI
) -> tuple[pd.DataFrame, list[dict]]:
    """Return (adjusted_df, events). Bars strictly older than each event are scaled by
    its ratio so the series is continuous. Idempotent: a continuous series detects no
    events and is returned unchanged (so it is safe to re-run after every ingest)."""
    if df.empty or "adj_close" not in df:
        return df, []
    events = detect_events(df["adj_close"], lo, hi)
    if not events:
        return df, []
    event_idx = {df.index.get_loc(e["date"]): e["ratio"] for e in events}
    n = len(df)
    factors = np.ones(n)
    factor = 1.0
    for i in range(n - 1, -1, -1):  # newest → oldest
        factors[i] = factor
        if i in event_idx:          # event at bar i → all OLDER bars scale by its ratio
            factor *= event_idx[i]
    out = df.copy()
    for col in ("open", "high", "low", "close", "adj_close"):
        if col in out:
            out[col] = out[col].to_numpy(dtype=float) * factors
    # Volume scales *inversely* to price across a split/bonus (more shares ⇒ proportionally
    # more volume), so older bars are divided by the same factors to stay on the new share
    # base. Keeps ADV/RVOL continuous (factors are strictly positive ⇒ no div-by-zero).
    if "volume" in out:
        out["volume"] = out["volume"].to_numpy(dtype=float) / factors
    return out, events
