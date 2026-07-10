from __future__ import annotations

import asyncio

import pandas as pd

from app.core.db import init_db
from app.modules.market_data import repository as price_repo
from app.modules.market_data.corporate_actions import back_adjust
from app.modules.market_data.repository import BENCHMARK, FX
from app.modules.market_data.synthetic_sectors import build_sector_indices
from app.modules.market_data.yfinance_source import fetch_ohlcv
from app.modules.universe.listing_ingest import ingest_listing_periods
from app.modules.universe.repository import all_sectors, scoring_universe
from app.modules.universe.seed import load_seeds


async def ingest_prices(symbols: list[str], period: str = "5y") -> dict:
    ok, failed, bars = [], [], 0
    for i, sym in enumerate(symbols, 1):
        try:
            df = await asyncio.to_thread(fetch_ohlcv, sym, period)
            if df.empty:
                failed.append(sym)
            else:
                bars += await price_repo.write_bars(sym, df)
                ok.append(sym)
        except Exception as e:  # noqa: BLE001 — network/source flakiness is expected
            failed.append(sym)
            print(f"  ! {sym}: {e}")
        if i % 20 == 0:
            print(f"  ...{i}/{len(symbols)} ({len(failed)} failed so far)")
    return {"ok": len(ok), "failed": failed, "bars": bars}


async def build_synthetic_indices() -> int:
    candidates = await scoring_universe()
    panel = await price_repo.load_panel(candidates)
    sector_of = await all_sectors()
    synth = build_sector_indices(panel, sector_of)
    total = 0
    for sym, df in synth.items():
        total += await price_repo.write_bars(sym, df)
    print(f"  built {len(synth)} synthetic sector indices ({total} bars)")
    return len(synth)


async def repair_all_prices() -> dict:
    """Post-ingest pass: back-adjust unadjusted corporate actions (splits/bonuses) across
    ALL symbols so price returns are continuous. Idempotent — run after ingest-prices /
    bootstrap and BEFORE compute-signals. Writes only the bars that actually changed
    (the pre-event history), flagged 'ca_adjusted'; logs every event for audit."""
    await init_db()
    symbols = await price_repo.known_symbols()
    repaired, total_events, log = 0, 0, []
    for sym in symbols:
        df = await price_repo.load_series(sym)
        if df.empty:
            continue
        adj, events = back_adjust(df)
        if not events:
            continue
        changed = adj[adj["adj_close"].to_numpy() != df["adj_close"].to_numpy()]
        if changed.empty:
            continue
        flags = {pd.Timestamp(ts).to_pydatetime(): ["ca_adjusted"] for ts in changed.index}
        await price_repo.write_bars(sym, changed, flags)
        repaired += 1
        total_events += len(events)
        for e in events:
            log.append(f"{sym} {pd.Timestamp(e['date']).date()} ratio={e['ratio']:.4f} ({len(changed)} bars)")
    for line in log:
        print("  repaired:", line)
    return {"symbols_repaired": repaired, "events": total_events}


async def bootstrap(period: str = "5y") -> dict:
    await init_db()
    print("Loading seeds...")
    seeds = await load_seeds()
    print(f"  seeds: {seeds}")
    print("Loading official listing lifecycle...")
    listings = await ingest_listing_periods()
    print(f"  listings: {listings}")
    candidates = await scoring_universe()
    symbols = candidates + [BENCHMARK, FX]
    print(f"Ingesting {len(symbols)} symbols ({period}) from yfinance...")
    result = await ingest_prices(symbols, period)
    print(f"  prices: ok={result['ok']} failed={len(result['failed'])} bars={result['bars']}")
    print("Building synthetic sector indices...")
    n_synth = await build_synthetic_indices()
    return {
        "seeds": seeds,
        "listings": listings,
        "prices": result,
        "synthetic_sectors": n_synth,
    }
