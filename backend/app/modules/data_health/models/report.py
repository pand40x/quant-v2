"""Pure domain types for the health report. No I/O imports."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Status(StrEnum):
    GREEN = "green"
    AMBER = "amber"
    RED = "red"
    UNKNOWN = "unknown"
    SKIPPED = "skipped"


# Rollup priority: only GREEN/AMBER/RED order; UNKNOWN/SKIPPED are neutral (0).
PRIORITY: dict[Status, int] = {
    Status.RED: 3,
    Status.AMBER: 2,
    Status.GREEN: 1,
    Status.UNKNOWN: 0,
    Status.SKIPPED: 0,
}


@dataclass(frozen=True, slots=True)
class Finding:
    check_id: str
    status: Status
    summary_tr: str
    metric: float | None = None
    detail: dict | None = None


@dataclass(frozen=True, slots=True)
class JobRunView:
    job: str
    started_at: str | None
    finished_at: str | None
    status: str             # "ok" | "fail" | "skipped" | "running"
    rows: int | None
    error: str | None


@dataclass(frozen=True, slots=True)
class SourceHealth:
    source_id: str
    name_tr: str
    role: str               # input | output | seed
    status: Status
    collections: list[str]
    feeds: list[str]
    ingest_cmd: str
    last_updated: str | None
    coverage_pct: float | None
    expected_n: int | None
    present_n: int | None
    pit_field: str | None
    last_job: JobRunView | None
    findings: list[Finding]


@dataclass(frozen=True, slots=True)
class ManifestSource:
    name_tr: str
    collection: str
    desc_tr: str
    feeds_tr: list[str]


@dataclass(frozen=True, slots=True)
class ManifestGroup:
    group_tr: str
    sources: list[ManifestSource]


@dataclass(frozen=True, slots=True)
class HealthReport:
    generated_at: str
    overall: Status
    counts: dict[str, int]
    scoring_universe_n: int
    sources: list[SourceHealth]
    manifest: list[ManifestGroup] = field(default_factory=list)
