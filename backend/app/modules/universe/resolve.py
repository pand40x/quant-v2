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
    reference_calendar: pd.DatetimeIndex | None = None,
    max_staleness_sessions: int = 0,
    listing_periods: dict[str, dict] | None = None,
) -> list[str]:
    """Resolve tradable names using only information available at ``at``.

    A candidate must have enough trailing liquidity *and* a recent bar on the
    reference exchange calendar. This prevents suspended/delisted names from
    entering a basket through an indefinitely stale last price. Historical
    symbols already retained in ``SectorMap``/prices remain eligible for dates
    inside their observed trading life; seed loading never deletes them.
    """
    at_ts = pd.Timestamp(at)
    required_date: pd.Timestamp | None = None
    allowed_dates: set[pd.Timestamp] | None = None
    if reference_calendar is not None:
        calendar = pd.DatetimeIndex(reference_calendar[reference_calendar <= at_ts])
        if len(calendar):
            max_staleness_sessions = max(0, int(max_staleness_sessions))
            allowed = calendar[-(max_staleness_sessions + 1) :]
            allowed_dates = {pd.Timestamp(value) for value in allowed}
            required_date = pd.Timestamp(calendar[-1])
    eligible: list[str] = []
    for sym in candidates:
        if listing_periods is not None:
            lifecycle = listing_periods.get(sym)
            if lifecycle is None:
                continue
            listed_at = pd.Timestamp(lifecycle["listed_at"]).tz_localize(None)
            delisted_raw = lifecycle.get("delisted_at")
            delisted_at = (
                pd.Timestamp(delisted_raw).tz_localize(None) if delisted_raw is not None else None
            )
            if at_ts < listed_at or (delisted_at is not None and at_ts > delisted_at):
                continue
        df = panel.get(sym)
        if df is None or df.empty:
            continue
        window = df[df.index <= at_ts].tail(lookback)
        if len(window) < lookback:
            continue
        if allowed_dates is not None and pd.Timestamp(window.index[-1]) not in allowed_dates:
            continue
        if required_date is not None and window.index[-1] > required_date:
            continue
        adv = float((window["close"] * window["volume"]).mean())
        if adv >= min_adv_try:
            eligible.append(sym)
    return sorted(eligible)
