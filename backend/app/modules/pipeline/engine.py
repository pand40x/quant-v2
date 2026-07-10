"""Engine — wires data + universe + strategy together. Live mode only (Phase 1)."""
from __future__ import annotations

import pandas as pd

from app.domain.types import ScoredSymbol
from app.modules.algorithms.registry import SCORING
from app.modules.market_data.repository import BENCHMARK, FX, load_panel
from app.modules.market_data.synthetic_sectors import synth_symbol
from app.modules.pipeline.data_loader import build_contexts
from app.modules.pipeline.runner import run_strategy
from app.modules.strategy.builtin import MOMENTUM_BREAKOUT
from app.modules.strategy.config import StrategyConfig
from app.modules.universe.repository import all_sectors, scoring_universe
from app.modules.universe.resolve import resolve_universe


async def load_full_panel() -> tuple[dict[str, pd.DataFrame], dict[str, str], list[str]]:
    """Load every series the engine could need, once."""
    sector_of = await all_sectors()
    candidates = await scoring_universe()
    synth = [synth_symbol(s) for s in set(sector_of.values())]
    needed = sorted(set(candidates + [BENCHMARK, FX] + synth))
    panel = await load_panel(needed)
    return panel, sector_of, candidates


def run_at(
    panel: dict[str, pd.DataFrame],
    sector_of: dict[str, str],
    candidates: list[str],
    at: pd.Timestamp,
    config: StrategyConfig = MOMENTUM_BREAKOUT,
    fundamentals_map: dict[str, dict] | None = None,
    analyst_map: dict[str, dict] | None = None,
    foreign_map: dict[str, dict] | None = None,
    dilution_map: dict[str, dict] | None = None,
    bank_ratios_map: dict[str, dict] | None = None,
    listing_periods: dict[str, dict] | None = None,
) -> list[ScoredSymbol]:
    benchmark = panel.get(BENCHMARK)
    eligible = resolve_universe(
        candidates,
        panel,
        at,
        reference_calendar=benchmark.index if benchmark is not None else None,
        listing_periods=listing_periods,
    )
    contexts = build_contexts(
        panel, sector_of, eligible, at, fundamentals_map, analyst_map,
        foreign_map, dilution_map, bank_ratios_map,
    )
    if not contexts:
        return []
    return run_strategy(contexts, config)


async def run_live(at: pd.Timestamp | None = None) -> list[ScoredSymbol]:
    from app.modules.universe.repository import listing_periods_map

    panel, sector_of, candidates = await load_full_panel()
    listing_periods = await listing_periods_map()
    if at is None:
        benchmark = panel.get(BENCHMARK)
        at = (
            benchmark.index.max()
            if benchmark is not None and not benchmark.empty
            else max((df.index.max() for df in panel.values()), default=pd.Timestamp.utcnow())
        )
    return run_at(
        panel,
        sector_of,
        candidates,
        pd.Timestamp(at),
        listing_periods=listing_periods or None,
    )


__all__ = ["load_full_panel", "run_at", "run_live", "SCORING"]
