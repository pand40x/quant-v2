"""run_job — the single wrapper every cron trigger calls.

Pipeline: holiday/weekend guard → fcntl.flock no-overlap lock → upstream `requires`
check → start_run → retry/backoff loop with asyncio.wait_for timeout → finish_run →
best-effort alert → process exit code (0 ok/skip, 1 fail).

Beanie/Mongo is NEVER touched here — only via app.modules.ops.repository.
"""
from __future__ import annotations

import asyncio
import contextlib
import fcntl
import logging
import os
import traceback
from datetime import date, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.core.clock import is_trading_day, previous_trading_day
from app.modules.ops import repository as repo
from app.modules.ops.jobs import DAILY_JOBS, JOBS, JobSpec

log = logging.getLogger("quant.ops")

_BACKOFF_CAP_S = 300


# --------------------------------------------------------------------------- #
# Paths / env                                                                  #
# --------------------------------------------------------------------------- #
def run_dir() -> Path:
    """QUANT_RUN_DIR override, else platform default (macOS Application Support)."""
    env = os.environ.get("QUANT_RUN_DIR")
    if env:
        return Path(env)
    return Path.home() / "Library" / "Application Support" / "quant-v2"


def _lock_path(job: str) -> Path:
    d = run_dir() / "locks"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{job}.lock"


def _setup_logging(job: str) -> None:
    """Attach a per-job RotatingFileHandler once (5MB x5)."""
    logs = run_dir() / "logs"
    with contextlib.suppress(OSError):
        logs.mkdir(parents=True, exist_ok=True)
    handler_id = f"quant.ops.{job}"
    if any(getattr(h, "_quant_job", None) == handler_id for h in log.handlers):
        return
    try:
        h = RotatingFileHandler(logs / f"{job}.log", maxBytes=5_000_000, backupCount=5)
    except OSError:
        return
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    h._quant_job = handler_id  # type: ignore[attr-defined]
    log.addHandler(h)
    log.setLevel(logging.INFO)


# --------------------------------------------------------------------------- #
# Guards                                                                       #
# --------------------------------------------------------------------------- #
def _as_of(as_of_date: str | None) -> str:
    if as_of_date:
        return as_of_date
    today = datetime.now().date()
    d = today if is_trading_day(today) else previous_trading_day(today)
    return d.isoformat()


def _holiday_guard_blocks(job: str, force: bool, today: date) -> bool:
    """Daily jobs are no-op'd on weekends/holidays unless forced. Weekly/monthly
    jobs run on their own cron day regardless (PLAN §5.2 step 1)."""
    if force:
        return False
    if job not in DAILY_JOBS:
        return False
    return not is_trading_day(today)


async def _upstream_ok(spec: JobSpec, as_of_date: str) -> tuple[bool, str]:
    for req in spec.requires:
        if req == "prices":
            if not await repo.prices_ok_on(as_of_date):
                return False, "upstream prices not ok"
        elif req == "prices(any)":
            if not await repo.prices_ok_any():
                return False, "no successful prices run yet"
    return True, ""


# --------------------------------------------------------------------------- #
# Alerts (best-effort)                                                         #
# --------------------------------------------------------------------------- #
def _maybe_alert(job: str, status: str, error: str, duration_s: float, consec: int) -> None:
    """fail → always; skipped → only on the 2nd consecutive (PLAN §3). Never raises."""
    try:
        from app.modules.ops.notify import notify_job

        notify_job(job, status, error, duration_s, consec)
    except Exception:  # noqa: BLE001 — alerting must never crash the job
        log.debug("alert dispatch failed", exc_info=True)


# --------------------------------------------------------------------------- #
# Main wrapper                                                                 #
# --------------------------------------------------------------------------- #
async def run_job(
    job: str,
    *,
    as_of_date: str | None = None,
    host: str = "local",
    trigger: str = "cron",
    force: bool = False,
) -> int:
    """Run one job with stamping + locking + retry + timeout + alerting.

    Returns a process exit code: 0 for ok/skipped/no-op/already-running, 1 for fail.
    """
    spec = JOBS.get(job)
    if spec is None:
        log.error("unknown job %r", job)
        print(f"  ! unknown job {job!r}; known: {', '.join(sorted(JOBS))}")
        return 1

    _setup_logging(job)
    today = datetime.now().date()

    # 1) Holiday / weekend guard — no-op, no job_runs row.
    if _holiday_guard_blocks(job, force, today):
        msg = f"{job}: non-trading day ({today}) — no-op"
        log.info(msg)
        print(f"  {msg}")
        return 0

    as_of = _as_of(as_of_date)

    # 2) Lock — single fcntl.flock(LOCK_EX|LOCK_NB). No row written if held.
    lock_file = open(_lock_path(job), "w")  # noqa: SIM115 — held for the whole run
    try:
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            msg = f"{job}: already running (lock held) — skip"
            log.warning(msg)
            print(f"  {msg}")
            return 0

        from app.core.db import init_db

        await init_db()

        # 3) Upstream `requires` check — skip + stamp + exit 0 if unmet.
        ok, reason = await _upstream_ok(spec, as_of)
        if not ok:
            run_id = await repo.start_run(
                spec.health_key, as_of_date=as_of, host=host, trigger=trigger,
            )
            await repo.finish_run(run_id, "skipped", error=reason)
            consec = await repo.consecutive_failures(spec.health_key)
            log.warning("%s: skipped (%s)", job, reason)
            print(f"  {job}: skipped — {reason}")
            _maybe_alert(job, "skipped", reason, 0.0, consec)
            return 0

        # 4) start_run (status=running).
        run_id = await repo.start_run(
            spec.health_key, as_of_date=as_of, host=host, trigger=trigger,
        )

        # 5) Retry / backoff loop with timeout.
        rows: int | None = None
        last_err: str | None = None
        started = datetime.now()
        for attempt in range(spec.retries + 1):
            if attempt > 0:
                await repo.bump_attempt(run_id)
                delay = min(spec.backoff_base_s * (2 ** (attempt - 1)), _BACKOFF_CAP_S)
                log.info("%s: retry %d after %ds", job, attempt, delay)
                print(f"  {job}: retry {attempt} after {delay}s")
                await asyncio.sleep(delay)
            try:
                rows = await asyncio.wait_for(spec.run(as_of), timeout=spec.timeout_s)
                last_err = None
                break
            except TimeoutError:
                last_err = f"timeout after {spec.timeout_s}s"
                log.error("%s: %s (attempt %d)", job, last_err, attempt + 1)
            except Exception as e:  # noqa: BLE001 — capture, stamp, optionally retry
                last_err = f"{type(e).__name__}: {e}"
                log.error("%s: %s\n%s", job, last_err, traceback.format_exc())

        duration = (datetime.now() - started).total_seconds()

        # 6) finish_run + 7) alert.
        if last_err is None:
            await repo.finish_run(run_id, "ok", rows=rows)
            log.info("%s: ok rows=%s dur=%.1fs", job, rows, duration)
            print(f"  {job}: ok rows={rows} dur={duration:.1f}s")
            return 0
        await repo.finish_run(run_id, "fail", error=last_err)
        consec = await repo.consecutive_failures(spec.health_key)
        log.error("%s: FAIL %s", job, last_err)
        print(f"  {job}: FAIL — {last_err}")
        _maybe_alert(job, "fail", last_err, duration, consec)
        return 1
    finally:
        # 8) Release lock (closing the fd drops the flock).
        with contextlib.suppress(Exception):
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        lock_file.close()
