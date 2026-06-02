"""compute_all_signals — the cron target. Thin wrapper over the engine + persistence."""
from __future__ import annotations

import pandas as pd

from app.core.db import init_db
from app.modules.fundamentals.repository import load_analyst_map, load_fundamentals_view
from app.modules.isyatirim.repository import (
    load_dilution_map,
    load_foreign_map,
    load_isy_financials_view,
)
from app.modules.pipeline.engine import load_full_panel, run_at
from app.modules.signals.repository import write_signals
from app.modules.universe.repository import load_bank_ratios_map


async def compute_all_signals(date: str | None = None) -> dict:
    await init_db()
    panel, sector_of, candidates = await load_full_panel()
    if date:
        at = pd.Timestamp(date)
    else:
        at = max((df.index.max() for df in panel.values()), default=pd.Timestamp.utcnow())
    at_dt = pd.Timestamp(at).to_pydatetime()
    funds = await load_fundamentals_view(at_dt)  # yfinance
    isy_funds = await load_isy_financials_view(at_dt)  # İş Yatırım (BIST-native, parent NI, PIT)
    funds = {**funds, **isy_funds}  # İş Yatırım preferred where available
    analysts = await load_analyst_map()
    foreign = await load_foreign_map()  # live snapshot (latest)
    dilution = await load_dilution_map(at_dt)
    bank_ratios = await load_bank_ratios_map(at_dt)
    scored = run_at(
        panel, sector_of, candidates, pd.Timestamp(at),
        fundamentals_map=funds, analyst_map=analysts,
        foreign_map=foreign, dilution_map=dilution, bank_ratios_map=bank_ratios,
    )
    n = await write_signals(scored, pd.Timestamp(at).to_pydatetime())
    scored_count = sum(1 for s in scored if s.combined_score is not None)
    return {"date": str(pd.Timestamp(at).date()), "symbols": len(scored), "scored": scored_count, "written": n}
