"""Job registry. Each JobSpec wraps an EXISTING ingest/compute entrypoint (lazy
import) — business logic is never duplicated here.

`name` is the human cron name used on the CLI (`cron run <name>`). `health_key` is
the value stamped into job_runs.job and is what data_health joins on (it equals the
registry SourceSpec.job, i.e. the underlying CLI command). They differ because the
plan job catalog (§1/§5.1) uses friendly names while data_health keys on the ingest
command — keeping both consistent without changing data_health's join.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class JobSpec:
    name: str                                       # cron CLI name ("prices", "signals", ...)
    run: Callable[[str | None], Awaitable[int]]     # async fn(as_of_date) -> rows processed
    health_key: str                                 # job_runs.job value (data_health join key)
    requires: tuple[str, ...] = ()                  # ("prices",) | ("prices(any)",)
    retries: int = 0
    backoff_base_s: int = 30
    timeout_s: int = 1800


# --------------------------------------------------------------------------- #
# Thin async wrappers over existing module functions (lazy import inside each).#
# Each returns the number of rows/records processed for the job_runs stamp.    #
# --------------------------------------------------------------------------- #
async def _prices(as_of_date: str | None) -> int:
    """Daily OHLCV ingest THEN corporate-action repair (Phase 4) — prices must be
    clean before signals consume them."""
    from app.modules.market_data.ingest import ingest_prices, repair_all_prices
    from app.modules.market_data.repository import BENCHMARK, FX
    from app.modules.universe.listing_ingest import ingest_listing_periods
    from app.modules.universe.repository import scoring_universe

    await ingest_listing_periods()
    syms = await scoring_universe()
    res = await ingest_prices(syms + [BENCHMARK, FX], "1y")
    repair = await repair_all_prices()
    print(f"  repair: {repair}")
    return int(res.get("bars", 0))  # rows = bars written (matches job_runs.rows semantics)


async def _isy_foreign(as_of_date: str | None) -> int:
    from app.modules.isyatirim.ingest import bootstrap_isyatirim

    res = await bootstrap_isyatirim()
    return int(res.get("foreign", {}).get("symbols", 0))


async def _signals(as_of_date: str | None) -> int:
    from app.modules.signals.compute import compute_all_signals

    res = await compute_all_signals(as_of_date)
    return int(res.get("written", 0))


async def _fundamentals(as_of_date: str | None) -> int:
    from app.modules.fundamentals.ingest import bootstrap_fundamentals

    res = await bootstrap_fundamentals()
    return int(res.get("ok", res.get("fundamentals", 0)) or 0)


async def _isy_capital(as_of_date: str | None) -> int:
    from app.modules.isyatirim.ingest import bootstrap_isyatirim

    res = await bootstrap_isyatirim()
    return int(res.get("capital", {}).get("ok", 0))


async def _isy_financials(as_of_date: str | None) -> int:
    from app.modules.isyatirim.ingest import bootstrap_isyatirim

    res = await bootstrap_isyatirim()
    return int(res.get("financials", {}).get("ok", 0))


async def _bank_ratios(as_of_date: str | None) -> int:
    from app.modules.bank_data.ingest import bootstrap_bank_ratios

    res = await bootstrap_bank_ratios()
    return int(res.get("isyatirim_banks", 0)) + int(res.get("tbb_rows", 0))


async def _backtest(as_of_date: str | None) -> int:
    """Standard fixed 3yr backtest (config.backtest_years) — cadence only, never timerange.

    Also snapshots the horizon × stop A/B (fail-isolated) so the monthly
    panel's evidence block tracks the current engine instead of a stale
    hardcoded literal.
    """
    import logging

    from app.modules.backtest.engine import run_standard_backtest
    from app.modules.backtest.horizon import snapshot_horizon_runs

    res = await run_standard_backtest()
    try:
        await snapshot_horizon_runs()
    except Exception:  # noqa: BLE001 — evidence snapshot must not fail the weekly run
        logging.getLogger(__name__).exception("horizon snapshot failed (non-fatal)")
    return int(res.get("rebalances", res.get("trades", 0)) or 0)


async def _calibrate(as_of_date: str | None) -> int:
    from app.modules.backtest.calibration import run_calibration

    await run_calibration()
    return 1


# --------------------------------------------------------------------------- #
# Registry (PLAN §5.1). foreign-snapshot/isy-capital/isy-financials all call   #
# bootstrap_isyatirim for now — cadence differs at the cron level (§5.1 note); #
# content is idempotent. Split into sub-functions when isyatirim.ingest is.    #
# --------------------------------------------------------------------------- #
JOBS: dict[str, JobSpec] = {
    "prices":           JobSpec("prices", _prices, "ingest-prices", retries=2, timeout_s=1800),
    "foreign-snapshot": JobSpec("foreign-snapshot", _isy_foreign, "ingest-isyatirim", retries=2),
    "signals":          JobSpec("signals", _signals, "compute-signals", requires=("prices",)),
    "fundamentals":     JobSpec("fundamentals", _fundamentals, "ingest-fundamentals", retries=1),
    "isy-capital":      JobSpec("isy-capital", _isy_capital, "ingest-isyatirim", retries=1),
    "isy-financials":   JobSpec("isy-financials", _isy_financials, "ingest-isyatirim", retries=1, timeout_s=3600),
    "bank-ratios":      JobSpec("bank-ratios", _bank_ratios, "ingest-bank-ratios"),
    "backtest":         JobSpec("backtest", _backtest, "backtest", requires=("prices(any)",), timeout_s=3600),
    "calibrate":        JobSpec("calibrate", _calibrate, "calibrate", timeout_s=3600),
}


# Daily jobs are no-op'd on non-trading days; weekly/monthly jobs run on their own
# cron day (PLAN §5.2 step 1). Used by the runner's holiday/weekend guard.
DAILY_JOBS: frozenset[str] = frozenset({"prices", "foreign-snapshot", "signals"})
