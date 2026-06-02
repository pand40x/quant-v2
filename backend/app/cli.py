"""Typer CLI — ingestion, signal compute, backtest."""
from __future__ import annotations

import asyncio

import typer

app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.command()
def bootstrap(period: str = "5y"):
    """Seed universe + ingest yfinance prices + build synthetic sector indices."""
    from app.modules.market_data.ingest import bootstrap as _bootstrap

    out = asyncio.run(_bootstrap(period))
    typer.echo(f"DONE: {out}")


@app.command("ingest-prices")
def ingest_prices(period: str = "5y"):
    from app.core.db import init_db
    from app.modules.market_data.ingest import ingest_prices as _ip
    from app.modules.market_data.repository import BENCHMARK, FX
    from app.modules.universe.seed import scoring_universe

    async def _run():
        await init_db()
        syms = await scoring_universe()
        return await _ip(syms + [BENCHMARK, FX], period)

    typer.echo(asyncio.run(_run()))


@app.command("repair-prices")
def repair_prices():
    """Back-adjust unadjusted corporate actions (splits/bonuses) in price data.
    Run after ingest-prices/bootstrap and before compute-signals. Idempotent."""
    from app.modules.market_data.ingest import repair_all_prices

    out = asyncio.run(repair_all_prices())
    typer.echo(f"DONE: {out}")


@app.command("compute-signals")
def compute_signals(date: str = typer.Option(None, help="YYYY-MM-DD; default latest")):
    from app.modules.signals.compute import compute_all_signals

    out = asyncio.run(compute_all_signals(date))
    typer.echo(f"DONE: {out}")


@app.command()
def backtest():
    """Run the standardized 3-year backtest over the BIST universe."""
    from app.modules.backtest.engine import run_standard_backtest

    out = asyncio.run(run_standard_backtest())
    typer.echo(f"DONE: backtest run {out}")


@app.command("ingest-fundamentals")
def ingest_fundamentals():
    """Ingest yfinance fundamentals + analyst data (banks/insurance excluded)."""
    from app.modules.fundamentals.ingest import bootstrap_fundamentals

    out = asyncio.run(bootstrap_fundamentals())
    typer.echo(f"DONE: {out}")


@app.command("ingest-isyatirim")
def ingest_isyatirim():
    """Ingest İş Yatırım: foreign-ratio snapshot + capital events + MaliTablo financials."""
    from app.modules.isyatirim.ingest import bootstrap_isyatirim

    out = asyncio.run(bootstrap_isyatirim())
    typer.echo(f"DONE: {out}")


@app.command("backfill-foreign")
def backfill_foreign():
    """Approximate near-term foreign-ratio backfill from chg_1w/chg_1m (thin seed)."""
    from app.core.db import init_db
    from app.modules.isyatirim.ingest import backfill_foreign_partial

    async def _run():
        await init_db()
        return await backfill_foreign_partial()

    typer.echo(f"DONE: {asyncio.run(_run())}")


@app.command("ingest-bank-ratios")
def ingest_bank_ratios():
    """Download + parse TBB per-bank quarterly ratios (SYR/NPL/ROE/NIM/cost)."""
    from app.modules.bank_data.ingest import bootstrap_bank_ratios

    out = asyncio.run(bootstrap_bank_ratios())
    typer.echo(f"DONE: {out}")


@app.command()
def calibrate():
    """Calibrate algorithm weights (train/test + walk-forward, anti-overfit)."""
    from app.modules.backtest.calibration import run_calibration

    out = asyncio.run(run_calibration())
    typer.echo(f"DONE: {out['decision']['rationale']}")


@app.command("calibrate-extended")
def calibrate_extended():
    """Phase-3 experiment: 8-factor vs 11-factor (adds vol_filter, low_risk_momentum,
    quality_value_momentum) weight calibration, train/test + walk-forward."""
    from app.modules.backtest.calibration import run_calibration_extended

    out = asyncio.run(run_calibration_extended())
    typer.echo(f"DONE: {out['decision']['rationale']}")


if __name__ == "__main__":
    app()
