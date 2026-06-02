"""Look-ahead discipline + determinism helpers.

Everything that asks "what did we know at time `at`?" goes through here.
A `date` is normalised to 23:59:59 UTC (end-of-day) so memberships / prices
*as of that day* are inclusive — the EOD fix from the design notes.
"""
from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache

from app.core.config import SEED_DIR


def as_of(at: date | datetime) -> datetime:
    """Normalise an as-of marker to an inclusive end-of-day UTC datetime."""
    if isinstance(at, datetime):
        return at if at.tzinfo else at.replace(tzinfo=UTC)
    return datetime.combine(at, time(23, 59, 59), tzinfo=UTC)


def to_date(at: date | datetime) -> date:
    return at.date() if isinstance(at, datetime) else at


# --------------------------------------------------------------------------- #
# Trading-day calendar (weekend + hand-maintained BIST holiday seed)          #
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=1)
def load_holidays() -> frozenset[date]:
    """BIST official holidays from data/seed/bist_holidays.txt (one YYYY-MM-DD per
    line, '#' comments ignored). Missing/empty file → only the weekend guard applies."""
    path = SEED_DIR / "bist_holidays.txt"
    if not path.exists():
        return frozenset()
    out: set[date] = set()
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        try:
            out.add(date.fromisoformat(line))
        except ValueError:
            continue
    return frozenset(out)


def is_trading_day(d: date) -> bool:
    """Weekday (Mon-Fri) AND not a BIST holiday."""
    return d.weekday() < 5 and d not in load_holidays()


def previous_trading_day(d: date) -> date:
    """The most recent trading day strictly before `d`."""
    cur = d - timedelta(days=1)
    while not is_trading_day(cur):
        cur -= timedelta(days=1)
    return cur
