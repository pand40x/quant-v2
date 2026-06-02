"""Point-in-time universe resolution with a liquidity floor.

Pure function over an in-memory price panel so it is identical in live + backtest
and trivially testable. Look-ahead safe: only bars with ts <= `at` are consulted.
"""
from __future__ import annotations

from datetime import date, datetime

import pandas as pd

MIN_ADV_TRY = 1_000_000.0
ADV_LOOKBACK = 20


def resolve_universe(
    candidates: list[str],
    panel: dict[str, pd.DataFrame],
    at: date | datetime,
    min_adv_try: float = MIN_ADV_TRY,
    lookback: int = ADV_LOOKBACK,
) -> list[str]:
    at_ts = pd.Timestamp(at)
    eligible: list[str] = []
    for sym in candidates:
        df = panel.get(sym)
        if df is None or df.empty:
            continue
        window = df[df.index <= at_ts].tail(lookback)
        if len(window) < lookback:
            continue
        adv = float((window["close"] * window["volume"]).mean())
        if adv >= min_adv_try:
            eligible.append(sym)
    return sorted(eligible)
