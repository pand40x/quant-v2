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
from app.modules.market_data.repository import BENCHMARK
from app.modules.pipeline.engine import load_full_panel, run_at
from app.modules.signals.repository import available_months, write_signals
from app.modules.universe.repository import listing_periods_map, load_bank_ratios_map


def _merge_funds(yf: dict, isy: dict) -> dict:
    """Field-level merge: İş Yatırım preferred per NON-NULL field (parent NI etc.),
    but keep yfinance-only fields — crucially `shares`, which İşY MaliTablo lacks —
    so value_composite / quality_value_momentum still fire for İşY-covered symbols.
    A naive symbol-level {**yf, **isy} would drop yfinance shares and cripple them."""
    out: dict = {sym: {p: dict(v) for p, v in val.items()} for sym, val in yf.items()}
    for sym, iv in isy.items():
        base = out.setdefault(sym, {})
        for period in ("cur", "prev"):
            ip = iv.get(period)
            if not ip:
                continue
            merged = dict(base.get(period) or {})
            merged.update({k: v for k, v in ip.items() if v is not None})
            base[period] = merged
    return out


async def compute_all_signals(date: str | None = None) -> dict:
    await init_db()
    panel, sector_of, candidates = await load_full_panel()
    if date:
        at = pd.Timestamp(date)
    else:
        at = max((df.index.max() for df in panel.values()), default=pd.Timestamp.utcnow())
    at_dt = pd.Timestamp(at).to_pydatetime()
    funds_yf = await load_fundamentals_view(at_dt)  # yfinance (has shares)
    isy_funds = await load_isy_financials_view(at_dt)  # İş Yatırım (parent NI, PIT; no shares)
    funds = _merge_funds(funds_yf, isy_funds)  # İşY preferred per field; keep yfinance shares
    analysts = await load_analyst_map(at_dt)
    foreign = await load_foreign_map()  # live snapshot (latest)
    dilution = await load_dilution_map(at_dt)
    bank_ratios = await load_bank_ratios_map(at_dt)
    listing_periods = await listing_periods_map()
    scored = run_at(
        panel, sector_of, candidates, pd.Timestamp(at),
        fundamentals_map=funds, analyst_map=analysts,
        foreign_map=foreign, dilution_map=dilution, bank_ratios_map=bank_ratios,
        listing_periods=listing_periods or None,
    )
    n = await write_signals(scored, pd.Timestamp(at).to_pydatetime())
    scored_count = sum(1 for s in scored if s.combined_score is not None)
    return {"date": str(pd.Timestamp(at).date()), "symbols": len(scored), "scored": scored_count, "written": n}


async def backfill_signals(months: int | None = 36, mode: str = "live") -> dict:
    """Reconstruct historical monthly opening snapshots, look-ahead-safe.

    For each month's first benchmark trading day we recompute the price-based
    signals point-in-time (``run_at`` slices ``df[df.index <= at]``) and persist
    the full scored universe, so the monthly-strategy month picker can show past
    baskets instead of only the months that happened to be computed live.

    - Months that already have stored snapshots are skipped, so real live data
      (with its observability factors) is never overwritten.
    - Fundamental/observability factors are intentionally left empty: there is no
      point-in-time history for them and they carry zero scoring weight, so the
      reconstructed picks match the look-ahead-safe backtest exactly.

    Idempotent: re-running only (re)writes the same reconstructed months.
    """
    await init_db()
    panel, sector_of, candidates = await load_full_panel()
    listing_periods = await listing_periods_map()
    bench = panel.get(BENCHMARK)
    if bench is None or bench.empty:
        raise RuntimeError("benchmark series unavailable; cannot derive month boundaries")
    idx = bench.index
    first_days = (
        pd.Series(idx, index=idx).groupby([idx.year, idx.month]).min().sort_values().tolist()
    )
    existing = set(await available_months(mode=mode))  # never clobber stored months
    first_days = [d for d in first_days if pd.Timestamp(d).strftime("%Y-%m") not in existing]
    if months is not None:
        first_days = first_days[-months:]

    written: list[dict] = []
    for at in first_days:
        scored = run_at(
            panel,
            sector_of,
            candidates,
            pd.Timestamp(at),
            listing_periods=listing_periods or None,
        )
        scored_count = sum(1 for s in scored if s.combined_score is not None)
        if scored_count == 0:
            continue  # too little history this early — skip the empty month
        n = await write_signals(scored, pd.Timestamp(at).to_pydatetime(), mode=mode)
        written.append(
            {"date": str(pd.Timestamp(at).date()), "symbols": len(scored), "scored": scored_count, "written": n}
        )
    return {"months_written": len(written), "skipped_existing": sorted(existing), "results": written}
