from __future__ import annotations

import asyncio

from app.core.db import init_db
from app.modules.market_data import repository as price_repo
from app.modules.market_data.repository import BENCHMARK, FX
from app.modules.market_data.synthetic_sectors import build_sector_indices
from app.modules.market_data.yfinance_source import fetch_ohlcv
from app.modules.universe.repository import all_sectors
from app.modules.universe.seed import load_seeds, scoring_universe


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


async def bootstrap(period: str = "5y") -> dict:
    await init_db()
    print("Loading seeds...")
    seeds = await load_seeds()
    print(f"  seeds: {seeds}")
    candidates = await scoring_universe()
    symbols = candidates + [BENCHMARK, FX]
    print(f"Ingesting {len(symbols)} symbols ({period}) from yfinance...")
    result = await ingest_prices(symbols, period)
    print(f"  prices: ok={result['ok']} failed={len(result['failed'])} bars={result['bars']}")
    print("Building synthetic sector indices...")
    n_synth = await build_synthetic_indices()
    return {"seeds": seeds, "prices": result, "synthetic_sectors": n_synth}
