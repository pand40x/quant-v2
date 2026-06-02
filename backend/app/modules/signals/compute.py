"""compute_all_signals — the cron target. Thin wrapper over the engine + persistence."""
from __future__ import annotations

import pandas as pd

from app.core.db import init_db
from app.modules.fundamentals.repository import load_analyst_map, load_fundamentals_view
from app.modules.pipeline.engine import load_full_panel, run_at
from app.modules.signals.repository import write_signals


async def compute_all_signals(date: str | None = None) -> dict:
    await init_db()
    panel, sector_of, candidates = await load_full_panel()
    if date:
        at = pd.Timestamp(date)
    else:
        at = max((df.index.max() for df in panel.values()), default=pd.Timestamp.utcnow())
    funds = await load_fundamentals_view(pd.Timestamp(at).to_pydatetime())
    analysts = await load_analyst_map()
    scored = run_at(panel, sector_of, candidates, pd.Timestamp(at), fundamentals_map=funds, analyst_map=analysts)
    n = await write_signals(scored, pd.Timestamp(at).to_pydatetime())
    scored_count = sum(1 for s in scored if s.combined_score is not None)
    return {"date": str(pd.Timestamp(at).date()), "symbols": len(scored), "scored": scored_count, "written": n}
