"""Pure execution accounting shared by standard and horizon backtests."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True, slots=True)
class PositionPeriodResult:
    ret: float
    status: str
    stop_date: str | None = None
    exit_price: float | None = None


@dataclass(frozen=True, slots=True)
class SleevePathResult:
    values: np.ndarray
    status: str
    stop_date: str | None = None


def price_on(df: pd.DataFrame | None, at: pd.Timestamp) -> float | None:
    """Adjusted close on the exact execution session; never backfill a trade."""
    if df is None or df.empty or "adj_close" not in df.columns:
        return None
    at = pd.Timestamp(at)
    if at not in df.index:
        return None
    value = float(df.loc[at, "adj_close"])
    return value if value > 0 else None


def mark_at_or_before(df: pd.DataFrame | None, at: pd.Timestamp) -> float | None:
    """Last observable mark for valuation only; must not be used as a trade fill."""
    if df is None or df.empty or "adj_close" not in df.columns:
        return None
    window = df[df.index <= pd.Timestamp(at)]
    if window.empty:
        return None
    value = float(window["adj_close"].iloc[-1])
    return value if value > 0 else None


def net_round_trip(gross_value: float, one_side_cost: float) -> float:
    """Net terminal value after symmetric proportional entry/exit slippage."""
    return gross_value * (1.0 - one_side_cost) / (1.0 + one_side_cost)


def position_period_return(
    df: pd.DataFrame | None,
    reference_calendar: pd.DatetimeIndex,
    entry_date: pd.Timestamp,
    exit_date: pd.Timestamp,
    *,
    stop_loss: float | None,
    one_side_cost: float,
    ppf_annual: float,
    ppf_settle_sessions: int,
) -> PositionPeriodResult:
    """One live-rule sleeve: exact t+1 fill, close stop, T+2 PPF, exact exit.

    A missing entry leaves that target-weight sleeve in cash. A missing planned
    exit is valued at its last observable mark but explicitly flagged unresolved;
    callers must not present a run containing such marks as execution-valid.
    """
    entry = price_on(df, entry_date)
    if entry is None:
        return PositionPeriodResult(ret=0.0, status="cash_no_entry")

    if stop_loss is not None and df is not None:
        window = df[(df.index > entry_date) & (df.index <= exit_date)]
        hit = window[window["adj_close"] <= entry * (1.0 - stop_loss)]
        if not hit.empty:
            stop_date = pd.Timestamp(hit.index[0])
            stop_price = float(hit["adj_close"].iloc[0])
            value = net_round_trip(stop_price / entry, one_side_cost)
            if ppf_annual > 0:
                calendar = pd.DatetimeIndex(
                    reference_calendar[
                        (reference_calendar >= stop_date) & (reference_calendar <= exit_date)
                    ]
                )
                investable_sessions = max(
                    0, len(calendar) - 1 - max(0, int(ppf_settle_sessions))
                )
                daily = (1.0 + ppf_annual) ** (1.0 / 252.0) - 1.0
                value *= (1.0 + daily) ** investable_sessions
            return PositionPeriodResult(
                ret=value - 1.0,
                status="stopped",
                stop_date=str(stop_date.date()),
                exit_price=stop_price,
            )

    exit_price = price_on(df, exit_date)
    if exit_price is not None:
        value = net_round_trip(exit_price / entry, one_side_cost)
        return PositionPeriodResult(
            ret=value - 1.0, status="closed", exit_price=exit_price
        )

    mark = mark_at_or_before(df, exit_date)
    if mark is None:
        return PositionPeriodResult(ret=0.0, status="unresolved_exit")
    # Entry slippage is realized; no fictional sell is charged at a stale mark.
    marked_value = (mark / entry) / (1.0 + one_side_cost)
    return PositionPeriodResult(
        ret=marked_value - 1.0,
        status="unresolved_exit",
        exit_price=mark,
    )


def sleeve_path(
    df: pd.DataFrame | None,
    dates: pd.DatetimeIndex,
    entry_date: pd.Timestamp,
    exit_date: pd.Timestamp,
    *,
    stop_loss: float | None,
    one_side_cost: float,
    ppf_annual: float,
    ppf_settle_sessions: int,
) -> SleevePathResult:
    """Daily marked sleeve path under the same rules as ``position_period_return``."""
    if len(dates) == 0:
        return SleevePathResult(np.array([], dtype=float), "cash_no_entry")
    entry = price_on(df, entry_date)
    if entry is None:
        return SleevePathResult(np.ones(len(dates), dtype=float), "cash_no_entry")

    stop_date: pd.Timestamp | None = None
    stop_value: float | None = None
    if stop_loss is not None and df is not None:
        window = df[(df.index > entry_date) & (df.index <= exit_date)]
        hit = window[window["adj_close"] <= entry * (1.0 - stop_loss)]
        if not hit.empty:
            stop_date = pd.Timestamp(hit.index[0])
            stop_value = net_round_trip(
                float(hit["adj_close"].iloc[0]) / entry, one_side_cost
            )

    ppf_daily = (1.0 + ppf_annual) ** (1.0 / 252.0) - 1.0 if ppf_annual > 0 else 0.0
    stop_pos: int | None = None
    if stop_date is not None:
        positions = np.flatnonzero(dates >= stop_date)
        stop_pos = int(positions[0]) if len(positions) else None

    values: list[float] = []
    for index, date in enumerate(dates):
        if stop_date is not None and date >= stop_date and stop_value is not None:
            sessions = (
                max(0, index - stop_pos - max(0, int(ppf_settle_sessions)))
                if stop_pos is not None
                else 0
            )
            values.append(stop_value * (1.0 + ppf_daily) ** sessions)
            continue
        mark = mark_at_or_before(df, date)
        relative = mark / entry if mark is not None else 1.0
        if date >= exit_date and price_on(df, exit_date) is not None:
            values.append(net_round_trip(relative, one_side_cost))
        else:
            values.append(relative / (1.0 + one_side_cost))

    if stop_date is not None:
        status = "stopped"
    elif price_on(df, exit_date) is None:
        status = "unresolved_exit"
    else:
        status = "closed"
    return SleevePathResult(
        values=np.asarray(values, dtype=float),
        status=status,
        stop_date=str(stop_date.date()) if stop_date is not None else None,
    )
