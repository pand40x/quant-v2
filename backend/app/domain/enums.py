from __future__ import annotations

from enum import StrEnum


class Label(StrEnum):
    STRONG_BUY = "STRONG_BUY"
    BUY = "BUY"
    HOLD = "HOLD"
    AVOID = "AVOID"


class Regime(StrEnum):
    BULL = "BULL"
    BEAR = "BEAR"
    PANIC = "PANIC"
    UNKNOWN = "UNKNOWN"
