"""Builds per-symbol evaluation contexts from an in-memory price panel.

Identical logic in live + backtest. Every frame is sliced to ts <= at (look-ahead safe).
"""
from __future__ import annotations

import pandas as pd

from app.modules.algorithms.base import SymbolContext
from app.modules.market_data.repository import BENCHMARK, FX
from app.modules.market_data.synthetic_sectors import synth_symbol


def _slice(df: pd.DataFrame | None, at: pd.Timestamp) -> pd.DataFrame | None:
    if df is None:
        return None
    out = df[df.index <= at]
    return out if not out.empty else None


def build_contexts(
    panel: dict[str, pd.DataFrame],
    sector_of: dict[str, str],
    symbols: list[str],
    at: pd.Timestamp,
    fundamentals_map: dict[str, dict] | None = None,
    analyst_map: dict[str, dict] | None = None,
    foreign_map: dict[str, dict] | None = None,
    dilution_map: dict[str, dict] | None = None,
    bank_ratios_map: dict[str, dict] | None = None,
) -> list[SymbolContext]:
    bench = _slice(panel.get(BENCHMARK), at)
    fx = _slice(panel.get(FX), at)
    fundamentals_map = fundamentals_map or {}
    analyst_map = analyst_map or {}
    foreign_map = foreign_map or {}
    dilution_map = dilution_map or {}
    bank_ratios_map = bank_ratios_map or {}
    contexts: list[SymbolContext] = []
    for sym in symbols:
        df = _slice(panel.get(sym), at)
        if df is None or len(df) < 15:
            continue
        sector = sector_of.get(sym)
        sidx = _slice(panel.get(synth_symbol(sector)), at) if sector else None
        contexts.append(
            SymbolContext(
                symbol=sym, prices=df, at=at, sector=sector,
                benchmark=bench, sector_index=sidx, fx=fx,
                fundamentals=fundamentals_map.get(sym),
                analyst=analyst_map.get(sym),
                foreign=foreign_map.get(sym),
                dilution=dilution_map.get(sym),
                bank_ratios=bank_ratios_map.get(sym),
            )
        )
    return contexts
