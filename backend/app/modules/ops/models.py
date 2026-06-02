"""JobRun document — the persistent record of every cron job run (skip included).

This is the single source of truth the Data Health panel reads. Beanie/Mongo is
touched ONLY in modules/ops/repository.py; this file is just the schema.
"""
from __future__ import annotations

from datetime import datetime

import pymongo
from beanie import Document


class JobRun(Document):
    """One stamped run of a cron job. status vocab: running|ok|fail|skipped."""

    job: str                                  # health-key: "ingest-prices", "compute-signals", ...
    started_at: datetime                      # UTC, stamped at wrapper start
    finished_at: datetime | None = None       # UTC, stamped on finish/fail/skip
    status: str = "running"                   # running | ok | fail | skipped
    rows: int | None = None                   # records processed (job returns it)
    error: str | None = None                  # fail/skip reason (<=500 chars)
    duration_s: float | None = None           # finished_at - started_at
    attempts: int = 1                         # retry counter (collapsed into one doc)
    as_of_date: str | None = None             # "YYYY-MM-DD" trading day (idempotency/upstream)
    host: str | None = None                   # "local" | "dokploy"
    trigger: str = "cron"                     # cron | manual

    class Settings:
        name = "job_runs"
        indexes = [
            pymongo.IndexModel([("job", 1), ("started_at", -1)]),                  # last-run
            pymongo.IndexModel([("job", 1), ("status", 1), ("started_at", -1)]),   # last-success
            pymongo.IndexModel([("started_at", -1)]),                              # global feed / TTL sweep
        ]
