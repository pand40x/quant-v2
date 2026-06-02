"""Look-ahead discipline + determinism helpers.

Everything that asks "what did we know at time `at`?" goes through here.
A `date` is normalised to 23:59:59 UTC (end-of-day) so memberships / prices
*as of that day* are inclusive — the EOD fix from the design notes.
"""
from __future__ import annotations

from datetime import UTC, date, datetime, time


def as_of(at: date | datetime) -> datetime:
    """Normalise an as-of marker to an inclusive end-of-day UTC datetime."""
    if isinstance(at, datetime):
        return at if at.tzinfo else at.replace(tzinfo=UTC)
    return datetime.combine(at, time(23, 59, 59), tzinfo=UTC)


def to_date(at: date | datetime) -> date:
    return at.date() if isinstance(at, datetime) else at
