"""DB-free unit tests for the cron/ops layer.

Covers: trading-day calendar (weekend/holiday), JobSpec registry integrity, the
fcntl.flock no-overlap lock (acquire twice → second blocks), and the holiday/weekend
guard. DB-dependent paths (start_run/finish_run, upstream checks, full run_job) need
Mongo and follow the project convention of not being unit-tested.
"""
from __future__ import annotations

import fcntl
import os
from datetime import date

from app.core.clock import is_trading_day, load_holidays, previous_trading_day
from app.modules.ops.jobs import DAILY_JOBS, JOBS, JobSpec
from app.modules.ops.notify import _should_send
from app.modules.ops.runner import _holiday_guard_blocks


# ------------------------------- trading day ------------------------------- #
def test_is_trading_day_weekday():
    # 2026-06-02 is a Tuesday and not in the holiday seed.
    assert is_trading_day(date(2026, 6, 2)) is True


def test_is_trading_day_weekend_false():
    assert is_trading_day(date(2026, 6, 6)) is False   # Saturday
    assert is_trading_day(date(2026, 6, 7)) is False   # Sunday


def test_is_trading_day_holiday_false():
    # New Year's Day is in data/seed/bist_holidays.txt.
    assert date(2026, 1, 1) in load_holidays()
    assert is_trading_day(date(2026, 1, 1)) is False


def test_previous_trading_day_skips_weekend():
    # Monday 2026-06-08 → previous trading day is Friday 2026-06-05 (no June holidays).
    assert previous_trading_day(date(2026, 6, 8)) == date(2026, 6, 5)


def test_previous_trading_day_skips_holiday():
    # 2026-01-01 (Thu) is a holiday → day before it (2026-01-02 Fri) is the previous
    # trading day relative to Saturday 2026-01-03.
    assert previous_trading_day(date(2026, 1, 3)) == date(2026, 1, 2)
    # And the previous trading day before the holiday itself is 2025-12-31 (Wed).
    assert previous_trading_day(date(2026, 1, 1)) == date(2025, 12, 31)


# ----------------------------- registry integrity ----------------------------- #
def test_jobs_registry_keys_match_spec_name():
    for name, spec in JOBS.items():
        assert isinstance(spec, JobSpec)
        assert spec.name == name


def test_jobs_registry_callables_and_timeouts():
    for spec in JOBS.values():
        assert callable(spec.run)
        assert spec.timeout_s > 0
        assert spec.retries >= 0
        assert spec.backoff_base_s > 0
        assert spec.health_key  # non-empty join key for data_health


def test_jobs_requires_vocabulary():
    valid = {"prices", "prices(any)"}
    for spec in JOBS.values():
        for req in spec.requires:
            assert req in valid


def test_signals_requires_prices_backtest_requires_any():
    assert JOBS["signals"].requires == ("prices",)
    assert JOBS["backtest"].requires == ("prices(any)",)


def test_daily_jobs_subset_of_registry():
    assert DAILY_JOBS <= set(JOBS)
    assert DAILY_JOBS == {"prices", "foreign-snapshot", "signals"}


def test_health_keys_are_known_cli_commands():
    # Stamped job_runs.job must equal a data_health registry SourceSpec.job so the
    # health panel joins on it. Guard against drift.
    from app.modules.data_health.models.registry import REGISTRY

    registry_jobs = {s.job for s in REGISTRY if s.job}
    for spec in JOBS.values():
        assert spec.health_key in registry_jobs


# ----------------------------- holiday/weekend guard ----------------------------- #
def test_holiday_guard_blocks_daily_on_weekend():
    assert _holiday_guard_blocks("prices", force=False, today=date(2026, 6, 6)) is True


def test_holiday_guard_skips_weekly_on_weekend():
    # backtest is a weekly job → runs on its own cron day even on a weekend.
    assert _holiday_guard_blocks("backtest", force=False, today=date(2026, 6, 6)) is False


def test_holiday_guard_force_overrides():
    assert _holiday_guard_blocks("prices", force=True, today=date(2026, 6, 6)) is False


def test_holiday_guard_passes_daily_on_trading_day():
    assert _holiday_guard_blocks("prices", force=False, today=date(2026, 6, 2)) is False


def test_holiday_guard_blocks_daily_on_holiday():
    assert _holiday_guard_blocks("signals", force=False, today=date(2026, 1, 1)) is True


# ----------------------------- fcntl lock no-overlap ----------------------------- #
def test_flock_second_acquire_blocks(tmp_path):
    """The exact mechanism the runner uses: LOCK_EX|LOCK_NB on an already-held lock
    raises BlockingIOError → the second invocation skips."""
    lock = tmp_path / "prices.lock"
    f1 = open(lock, "w")
    f2 = open(lock, "w")
    try:
        fcntl.flock(f1.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)  # first wins
        blocked = False
        try:
            fcntl.flock(f2.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)  # second must fail
        except BlockingIOError:
            blocked = True
        assert blocked is True
        # After releasing the first, the second can now acquire.
        fcntl.flock(f1.fileno(), fcntl.LOCK_UN)
        fcntl.flock(f2.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(f2.fileno(), fcntl.LOCK_UN)
    finally:
        f1.close()
        f2.close()


# ----------------------------- notify gating ----------------------------- #
def test_notify_sends_on_fail():
    assert _should_send("fail", 1) is True


def test_notify_silent_on_first_skip():
    assert _should_send("skipped", 1) is False


def test_notify_sends_on_second_consecutive_skip():
    assert _should_send("skipped", 2) is True


def test_notify_silent_on_ok():
    assert _should_send("ok", 5) is False


def test_run_dir_respects_env(tmp_path, monkeypatch):
    from app.modules.ops.runner import run_dir

    monkeypatch.setenv("QUANT_RUN_DIR", str(tmp_path))
    assert run_dir() == tmp_path
    monkeypatch.delenv("QUANT_RUN_DIR", raising=False)
    # Default falls back to a platform path (no crash, absolute).
    assert run_dir().is_absolute()
    os.environ.pop("QUANT_RUN_DIR", None)
