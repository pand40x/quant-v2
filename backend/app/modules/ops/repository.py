"""ALL Mongo reads/writes for job_runs. The ONLY place ops touches Beanie.

The runner calls these helpers; it never imports Beanie directly. Sibling modules
(data_health) may also call the read helpers — cross-module repository calls are fine.
"""
from __future__ import annotations

from datetime import UTC, datetime

from app.modules.ops.models import JobRun


def _utcnow() -> datetime:
    return datetime.now(UTC)


# --------------------------------------------------------------------------- #
# Write side (wrapper start/finish/retry stamps)                              #
# --------------------------------------------------------------------------- #
async def start_run(
    job: str,
    *,
    as_of_date: str | None,
    host: str,
    trigger: str,
    attempts: int = 1,
) -> str:
    run = JobRun(
        job=job, started_at=_utcnow(), status="running",
        as_of_date=as_of_date, host=host, trigger=trigger, attempts=attempts,
    )
    await run.insert()
    return str(run.id)


async def finish_run(
    run_id: str,
    status: str,
    *,
    rows: int | None = None,
    error: str | None = None,
) -> None:
    run = await JobRun.get(run_id)
    if run is None:
        return
    run.finished_at = _utcnow()
    run.status = status
    run.rows = rows
    run.error = (error or "")[:500] or None
    # Mongo round-trips datetimes as offset-naive; normalise before subtracting.
    started = run.started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=UTC)
    run.duration_s = (run.finished_at - started).total_seconds()
    await run.save()


async def bump_attempt(run_id: str) -> None:
    run = await JobRun.get(run_id)
    if run is None:
        return
    run.attempts += 1
    await run.save()


# --------------------------------------------------------------------------- #
# Read side (data_health + cron status/list + upstream checks)                #
# --------------------------------------------------------------------------- #
async def last_run(job: str) -> JobRun | None:
    """Most recent run of any status for `job`."""
    return await JobRun.find({"job": job}).sort("-started_at").first_or_none()


async def last_success(job: str) -> JobRun | None:
    """Most recent run with status == ok for `job`."""
    return await JobRun.find({"job": job, "status": "ok"}).sort("-started_at").first_or_none()


async def recent_runs(job: str, limit: int = 10) -> list[JobRun]:
    return await JobRun.find({"job": job}).sort("-started_at").limit(limit).to_list()


async def consecutive_failures(job: str, limit: int = 20) -> int:
    """Scan the last N non-running runs newest-first; count fail/skip until the first ok."""
    runs = (
        await JobRun.find({"job": job, "status": {"$ne": "running"}})
        .sort("-started_at")
        .limit(limit)
        .to_list()
    )
    n = 0
    for r in runs:
        if r.status == "ok":
            break
        n += 1
    return n


# --------------------------------------------------------------------------- #
# Upstream dependency check (PLAN §2 `requires` semantics)                    #
# --------------------------------------------------------------------------- #
async def prices_ok_on(as_of_date: str | None) -> bool:
    """True if today's (as_of_date) `prices` run succeeded.

    The stored job name for prices is its data_health key "ingest-prices".
    """
    if as_of_date is None:
        return await prices_ok_any()
    run = (
        await JobRun.find({"job": "ingest-prices", "status": "ok", "as_of_date": as_of_date})
        .sort("-started_at")
        .first_or_none()
    )
    return run is not None


async def prices_ok_any() -> bool:
    """True if price data exists at all (used by backtest's `prices(any)`).

    The plan's intent (§2 rule 3) is "an empty DB makes the backtest meaningless" —
    i.e. is there ANY price history. The most direct, bootstrap-independent signal is
    the price collection itself (a successful prices *run* may predate the cron era).
    Falls back to a successful prices job_run if the collection somehow can't be read.
    """
    from app.modules.market_data.models import PriceBar

    if await PriceBar.find({}).first_or_none() is not None:
        return True
    run = (
        await JobRun.find({"job": "ingest-prices", "status": "ok"})
        .sort("-started_at")
        .first_or_none()
    )
    return run is not None


async def delete_older_than(cutoff: datetime) -> int:
    """Prune job_runs older than `cutoff` (started_at). Returns count deleted."""
    res = await JobRun.find({"started_at": {"$lt": cutoff}}).delete()
    return res.deleted_count if res else 0
