"""Pure check functions over injected probe data. NO I/O — no beanie/pymongo/net.

Each check returns a Finding (or list). repository.py gathers the SourceProbe,
service.py wires context, this module only interprets. All DB-free testable.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from app.modules.data_health.models.registry import EXCLUDED_SECTORS, REGISTRY, SourceSpec
from app.modules.data_health.models.report import (
    PRIORITY,
    Finding,
    JobRunView,
    SourceHealth,
    Status,
)

# Coverage thresholds (fraction of expected universe present).
_COV_GREEN = 0.95
_COV_AMBER = 0.80
# Schema/range out-of-bounds tolerance.
_SCHEMA_AMBER = 0.02
# PIT-null tolerance.
_PIT_AMBER = 0.05
# Cross-validation median rel-diff thresholds.
_XVAL_GREEN = 0.10
_XVAL_AMBER = 0.25
_XVAL_MIN_COMMON = 5
# Missing-factor rate: allowance above the structural base.
_MFR_GREEN_SLACK = 0.10
_MFR_AMBER_SLACK = 0.25


@dataclass(slots=True)
class SourceProbe:
    """Cheap, deterministic read summary — pure input to checks (no raw docs)."""

    source_id: str
    exists: bool = False
    count: int = 0
    present_symbols: frozenset[str] = frozenset()
    latest_date: datetime | None = None
    range_violations: int = 0
    range_checked: int = 0
    pit_null: int = 0
    pit_future_or_inverted: int = 0
    extra: dict = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class CheckContext:
    today: date
    universe: frozenset[str]
    sectors: dict[str, str]          # symbol -> sector
    extra_price_symbols: frozenset[str] = frozenset()  # XU100/USDTRY/SYNTH_*


# --------------------------------------------------------------------------- #
# Coverage target universes (PLAN §2a)                                         #
# --------------------------------------------------------------------------- #
def expected_universe_for(spec: SourceSpec, ctx: CheckContext) -> frozenset[str]:
    uni = ctx.universe
    sid = spec.id
    if sid == "prices":
        return uni | ctx.extra_price_symbols
    if sid in ("fundamentals", "isy_financials", "analyst"):
        return frozenset(s for s in uni if ctx.sectors.get(s) not in EXCLUDED_SECTORS)
    if sid == "bank_ratios":
        return frozenset(s for s in uni if ctx.sectors.get(s) == "Banka")
    if sid in ("foreign", "capital_events", "signals", "listing_periods"):
        return uni
    # seed / output sources without a symbol universe → empty (coverage SKIPPED)
    return frozenset()


# --------------------------------------------------------------------------- #
# Individual checks                                                            #
# --------------------------------------------------------------------------- #
def check_existence(p: SourceProbe) -> Finding:
    if not p.exists or p.count == 0:
        return Finding("existence", Status.RED, "Koleksiyon boş veya yok", metric=0)
    return Finding(
        "existence", Status.GREEN, f"{p.count:,} belge".replace(",", "."),
        metric=float(p.count),
    )


def check_coverage(p: SourceProbe, expected: frozenset[str]) -> Finding:
    if not expected:
        return Finding("coverage", Status.SKIPPED, "Kapsam hedefi yok (statik/çıktı)")
    present = p.present_symbols & expected
    ratio = len(present) / len(expected)
    missing = sorted(expected - p.present_symbols)
    detail = {"expected": len(expected), "present": len(present), "missing": missing[:20]}
    summary = f"{len(present)}/{len(expected)} sembol (%{round(ratio * 100)})"
    if ratio >= _COV_GREEN:
        return Finding("coverage", Status.GREEN, summary, metric=round(ratio, 3), detail=detail)
    if ratio >= _COV_AMBER:
        return Finding("coverage", Status.AMBER, summary, metric=round(ratio, 3), detail=detail)
    return Finding("coverage", Status.RED, summary, metric=round(ratio, 3), detail=detail)


def _age_days(latest: datetime, today: date) -> int:
    return (today - latest.date()).days


def check_freshness(p: SourceProbe, spec: SourceSpec, today: date) -> Finding:
    pol = spec.freshness
    if pol is None:
        # Output/manual source: report latest, no threshold.
        if p.latest_date is None:
            return Finding("freshness", Status.SKIPPED, "Tarih yok (manuel/çıktı)")
        age = _age_days(p.latest_date, today)
        return Finding(
            "freshness", Status.SKIPPED,
            f"En güncel {p.latest_date.date().isoformat()} ({age}g) — eşiksiz",
            metric=float(age), detail={"latest": p.latest_date.date().isoformat()},
        )
    if pol.static:
        return Finding("freshness", Status.SKIPPED, "Statik seed — tazelik uygulanmaz")
    if p.latest_date is None:
        return Finding("freshness", Status.RED, "Tarih bulunamadı", metric=None)
    age = _age_days(p.latest_date, today)
    detail = {
        "latest": p.latest_date.date().isoformat(),
        "amber_after": pol.amber_after_days,
        "red_after": pol.red_after_days,
    }
    summary = (
        f"En güncel {p.latest_date.date().isoformat()} "
        f"(eşik {pol.amber_after_days}g)"
    )
    if age <= pol.amber_after_days:
        return Finding("freshness", Status.GREEN, summary, metric=float(age), detail=detail)
    if age <= pol.red_after_days:
        return Finding("freshness", Status.AMBER, summary, metric=float(age), detail=detail)
    return Finding("freshness", Status.RED, summary, metric=float(age), detail=detail)


def check_schema_range(p: SourceProbe, spec: SourceSpec) -> Finding:
    if p.range_checked == 0:
        return Finding("schema_range", Status.SKIPPED, "İncelenecek belge yok")
    ratio = p.range_violations / p.range_checked
    detail = {"checked": p.range_checked, "violations": p.range_violations}
    if p.range_violations == 0:
        return Finding("schema_range", Status.GREEN, "0 aralık-dışı", metric=0.0, detail=detail)
    summary = f"{p.range_violations} aralık-dışı (%{round(ratio * 100, 1)})"
    if ratio <= _SCHEMA_AMBER:
        return Finding("schema_range", Status.AMBER, summary, metric=round(ratio, 4), detail=detail)
    return Finding("schema_range", Status.RED, summary, metric=round(ratio, 4), detail=detail)


def check_price_discontinuity(p: SourceProbe) -> Finding:
    """Unadjusted corporate-action artifacts left in the price series (single-day
    adj_close jumps a BIST price-limit makes impossible). 0 = clean (repair-prices ran)."""
    n = int(p.extra.get("discontinuities", 0))
    if n == 0:
        return Finding(
            "price_discontinuity", Status.GREEN, "Düzeltilmemiş kurumsal işlem yok", metric=0.0
        )
    if n <= 3:
        return Finding(
            "price_discontinuity", Status.AMBER,
            f"{n} düzeltilmemiş fiyat süreksizliği — repair-prices çalıştır", metric=float(n),
        )
    return Finding(
        "price_discontinuity", Status.RED,
        f"{n} düzeltilmemiş süreksizlik (split/bedelsiz) — repair-prices çalıştır", metric=float(n),
    )


def check_pit_present(p: SourceProbe, spec: SourceSpec) -> Finding:
    if spec.pit_field is None:
        return Finding("pit_present", Status.SKIPPED, "PIT damgası yok (fiyat/çıktı)")
    if p.count == 0:
        return Finding("pit_present", Status.SKIPPED, "Belge yok")
    ratio = p.pit_null / p.count
    detail = {"field": spec.pit_field, "null": p.pit_null, "count": p.count}
    if p.pit_null == 0:
        return Finding(
            "pit_present", Status.GREEN, f"{spec.pit_field} dolu", metric=0.0, detail=detail
        )
    summary = f"{spec.pit_field} %{round(ratio * 100, 1)} null"
    if ratio <= _PIT_AMBER:
        return Finding("pit_present", Status.AMBER, summary, metric=round(ratio, 4), detail=detail)
    return Finding("pit_present", Status.RED, summary, metric=round(ratio, 4), detail=detail)


def check_pit_sanity(p: SourceProbe, spec: SourceSpec) -> Finding:
    # Only financials carry an available_at/release_date that must precede today
    # AND sit after period_end. capital_events.event_date is an announcement that
    # may legitimately be in the future → no sanity check there.
    if spec.pit_field is None or spec.id in ("capital_events", "listing_periods"):
        return Finding("pit_sanity", Status.SKIPPED, "PIT tutarlılık uygulanmaz")
    if p.count == 0:
        return Finding("pit_sanity", Status.SKIPPED, "Belge yok")
    if p.pit_future_or_inverted > 0:
        return Finding(
            "pit_sanity", Status.RED,
            f"{p.pit_future_or_inverted} look-ahead ihlali (gelecek/ters PIT)",
            metric=float(p.pit_future_or_inverted),
            detail={"violations": p.pit_future_or_inverted},
        )
    return Finding(
        "pit_sanity", Status.GREEN, "period_end ≤ available_at ≤ bugün", metric=0.0
    )


def check_cross_validation(cross: dict) -> Finding:
    n_common = cross.get("n_common", 0)
    if n_common < _XVAL_MIN_COMMON:
        return Finding(
            "cross_validation", Status.SKIPPED,
            f"Ortak sembol az ({n_common}<{_XVAL_MIN_COMMON})", metric=None,
            detail={"n_common": n_common},
        )
    ta = cross.get("total_assets")
    ni = cross.get("net_income")
    worst = max(v for v in (ta, ni) if v is not None)
    detail = {"total_assets": ta, "net_income": ni, "n_common": n_common}
    summary = (
        f"İşY vs yfinance net_income medyan |Δ| %{round((ni or 0) * 100)}"
        if ni is not None else "İşY vs yfinance tutarlılık"
    )
    if worst <= _XVAL_GREEN:
        return Finding("cross_validation", Status.GREEN, summary, metric=round(worst, 3), detail=detail)
    if worst <= _XVAL_AMBER:
        return Finding("cross_validation", Status.AMBER, summary, metric=round(worst, 3), detail=detail)
    return Finding("cross_validation", Status.RED, summary, metric=round(worst, 3), detail=detail)


def check_job_run(job: JobRunView | None, spec: SourceSpec, today: date) -> Finding:
    """Interpret the latest cron run for this source's job.

    JobRun vocab (modules/ops): ok | fail | skipped | running.
      - ok      → GREEN if fresh (≤ threshold), AMBER if stale, RED if very stale.
      - skipped → AMBER (intentional upstream skip — not a defect).
      - fail    → RED (last run errored).
      - running → RED only if stale (zombie past threshold); otherwise neutral UNKNOWN.
      - no record / unreadable date → UNKNOWN (never fake GREEN, never crash).
    """
    if spec.job is None:
        return Finding("job_run", Status.SKIPPED, "Cron işi yok (seed)")
    if job is None:
        return Finding(
            "job_run", Status.UNKNOWN,
            "job_runs kaydı yok (hiç koşmadı)", metric=None,
        )
    # Threshold = source freshness amber bound (fallback 7d for output/None policy).
    thr = spec.freshness.amber_after_days if spec.freshness else 7
    if thr <= 0:  # static
        thr = 7
    ts = job.finished_at or job.started_at
    age = None
    if ts:
        try:
            age = (today - datetime.fromisoformat(ts.replace("Z", "+00:00")).date()).days
        except (ValueError, AttributeError):
            age = None
    detail = {"job": job.job, "status": job.status, "age_days": age, "threshold": thr}
    if job.status == "fail":
        return Finding("job_run", Status.RED, "Son koşu başarısız", metric=None, detail=detail)
    if job.status == "skipped":
        return Finding(
            "job_run", Status.AMBER, "Son koşu atlandı (upstream)", metric=None, detail=detail
        )
    if job.status == "running":
        if age is not None and age > thr:
            return Finding(
                "job_run", Status.RED, "Koşu çok uzun süredir açık (zombie)",
                metric=None, detail=detail,
            )
        return Finding("job_run", Status.UNKNOWN, "Koşu sürüyor", metric=None, detail=detail)
    if job.status == "ok":
        if age is None:
            return Finding("job_run", Status.UNKNOWN, "Koşu tarihi okunamadı", detail=detail)
        if age <= thr:
            return Finding(
                "job_run", Status.GREEN, f"Son başarı {age}g önce", metric=float(age), detail=detail
            )
        if age <= 2 * thr:
            return Finding(
                "job_run", Status.AMBER, f"Son başarı {age}g önce (eşik {thr}g)",
                metric=float(age), detail=detail,
            )
        return Finding(
            "job_run", Status.RED, f"Son başarı çok eski ({age}g)", metric=float(age), detail=detail
        )
    return Finding("job_run", Status.UNKNOWN, f"Bilinmeyen koşu durumu: {job.status}", detail=detail)


def check_missing_factor_rate(
    factor: str, scores_summary: dict, expected_base: dict
) -> Finding:
    """One data-driven factor: realised None-rate minus its structural base vs slack.

    `scores_summary[factor] = {"none": int, "total": int}` from latest signals.
    `expected_base[factor]` = structurally-expected None fraction (sector exclusion +
    upstream data gap). The excess isolates coverage lost *beyond* what the known
    data gap predicts — a transform/wiring defect, not normal selectivity.
    """
    s = scores_summary.get(factor)
    if not s or s.get("total", 0) == 0:
        return Finding(f"missing_factor:{factor}", Status.SKIPPED, f"{factor}: veri yok")
    total = s["total"]
    none_rate = s.get("none", 0) / total
    base = expected_base.get(factor, 0.0)
    excess = none_rate - base
    detail = {"factor": factor, "none_rate": round(none_rate, 3), "base": round(base, 3)}
    summary = f"{factor}: None %{round(none_rate * 100)} (taban %{round(base * 100)})"
    if excess <= _MFR_GREEN_SLACK:
        return Finding(f"missing_factor:{factor}", Status.GREEN, summary,
                       metric=round(max(excess, 0.0), 3), detail=detail)
    if excess <= _MFR_AMBER_SLACK:
        return Finding(f"missing_factor:{factor}", Status.AMBER, summary,
                       metric=round(excess, 3), detail=detail)
    return Finding(f"missing_factor:{factor}", Status.RED, summary,
                   metric=round(excess, 3), detail=detail)


# --------------------------------------------------------------------------- #
# Rollups (PLAN §5)                                                            #
# --------------------------------------------------------------------------- #
def rollup(findings: list[Finding]) -> Status:
    """Source status = worst finding. existence/pit_sanity RED force RED.
    If only SKIPPED/UNKNOWN → UNKNOWN (never fake GREEN)."""
    for f in findings:
        if f.check_id in ("existence", "pit_sanity") and f.status is Status.RED:
            return Status.RED
    graded = [f.status for f in findings if PRIORITY[f.status] > 0]
    if not graded:
        return Status.UNKNOWN
    return max(graded, key=lambda s: PRIORITY[s])


def overall_rollup(sources: list[SourceHealth]) -> Status:
    """Overall = input/seed health; output staleness can only pull to AMBER."""
    inputs = [s.status for s in sources if s.role in ("input", "seed")]
    outputs = [s.status for s in sources if s.role == "output"]
    if any(s is Status.RED for s in inputs):
        return Status.RED
    has_amber = any(s is Status.AMBER for s in inputs)
    if any(s in (Status.AMBER, Status.RED) for s in outputs):
        has_amber = True  # output RED/stale degrades to AMBER, never RED
    if has_amber:
        return Status.AMBER
    if any(s is Status.GREEN for s in inputs):
        return Status.GREEN
    return Status.UNKNOWN


def build_source_health(
    p: SourceProbe,
    spec: SourceSpec,
    ctx: CheckContext,
    job: JobRunView | None,
    cross: dict | None = None,
    missing_findings: list[Finding] | None = None,
) -> SourceHealth:
    """Run the applicable checks for a source and roll them up."""
    findings: list[Finding] = []
    existence = check_existence(p)
    findings.append(existence)
    if existence.status is Status.RED:
        # Other checks meaningless; record them as SKIPPED for transparency.
        for cid in ("coverage", "freshness", "schema_range", "pit_present", "pit_sanity"):
            findings.append(Finding(cid, Status.SKIPPED, "Koleksiyon boş — atlandı"))
        findings.append(check_job_run(job, spec, ctx.today))
    else:
        expected = expected_universe_for(spec, ctx)
        findings.append(check_coverage(p, expected))
        findings.append(check_freshness(p, spec, ctx.today))
        findings.append(check_schema_range(p, spec))
        if "discontinuities" in p.extra:
            findings.append(check_price_discontinuity(p))
        if spec.pit_field is not None:
            findings.append(check_pit_present(p, spec))
            findings.append(check_pit_sanity(p, spec))
        if cross is not None:
            findings.append(check_cross_validation(cross))
        if missing_findings:
            findings.extend(missing_findings)
        findings.append(check_job_run(job, spec, ctx.today))

    status = rollup(findings)
    expected = expected_universe_for(spec, ctx)
    present_in = len(p.present_symbols & expected) if expected else None
    expected_n = len(expected) if expected else None
    coverage_pct = (present_in / expected_n) if expected_n else None
    return SourceHealth(
        source_id=spec.id,
        name_tr=spec.name_tr,
        role=spec.role,
        status=status,
        collections=list(spec.collections),
        feeds=list(spec.feeds),
        ingest_cmd=spec.ingest_cmd,
        last_updated=p.latest_date.date().isoformat() if p.latest_date else None,
        coverage_pct=round(coverage_pct, 3) if coverage_pct is not None else None,
        expected_n=expected_n,
        present_n=present_in,
        pit_field=spec.pit_field,
        last_job=job,
        findings=findings,
    )


def count_by_status(sources: list[SourceHealth]) -> dict[str, int]:
    counts = {s.value: 0 for s in Status}
    for src in sources:
        counts[src.status.value] += 1
    return counts


# --------------------------------------------------------------------------- #
# Missing-factor rate (PLAN §2c) — pure, from registry + universe              #
# --------------------------------------------------------------------------- #
# Only data-availability-driven factors are evaluated. The momentum/breakout
# SCORING algos are deliberately selective (fifty_two_week only scores names near
# their 52w high, trend_leaders only established uptrends, …) so a high None-rate
# is BY DESIGN (None ≠ 0, missing_as_zero handles it) — not a data defect. Their
# None-rate carries no data-health signal, so they are excluded here.
# quality_value_momentum is intentionally EXCLUDED: like the momentum scoring
# algos it is highly selective (needs financials + valuation + momentum aligned;
# live None-rate ~98% is by-design selectivity, not a data gap). Its data inputs
# are already covered by the isy_financials coverage check. piotroski, by
# contrast, scores almost every covered symbol → its None-rate tracks data
# availability and carries real signal.
DATA_DRIVEN_FACTORS: tuple[str, ...] = (
    "piotroski_fscore",
    "analyst_consensus",
    "foreign_flow",
    "dilution_flag",
    "bank_quality",
)

# Which source owns each data-driven factor (its missing-finding attaches there).
FACTOR_SOURCE: dict[str, str] = {
    "piotroski_fscore": "isy_financials",      # preferred over yfinance fundamentals
    "analyst_consensus": "analyst",
    "foreign_flow": "foreign",
    "dilution_flag": "capital_events",
    "bank_quality": "bank_ratios",
}


def structural_base(ctx: CheckContext, coverage_by_source: dict[str, float]) -> dict[str, float]:
    """Per data-driven factor: the None-rate that is structurally EXPECTED, so a
    matching realised None-rate is GREEN (not a defect). Combines sector exclusion
    with the upstream source's symbol coverage gap (a factor cannot score a symbol
    its source has no data for). Event-only sources cannot distinguish an
    unobserved symbol from a checked-clean symbol, so their coverage gap is the
    honest structural base."""
    uni = ctx.universe
    n = len(uni) or 1
    n_bank = sum(1 for s in uni if ctx.sectors.get(s) == "Banka")
    bank_frac = n_bank / n

    base: dict[str, float] = {}
    for factor in DATA_DRIVEN_FACTORS:
        src = FACTOR_SOURCE.get(factor)
        cov = coverage_by_source.get(src, 0.0) if src else 0.0
        data_gap = 1.0 - cov  # symbols whose source has no row → factor None
        if factor == "bank_quality":
            # only banks scored → non-banks legitimately None, plus any bank w/o data.
            base[factor] = 1.0 - bank_frac
        else:  # analyst, foreign, dilution → upstream data gap
            base[factor] = data_gap
    return base


# Drift guard helper used by tests: registry feeds ⊆ strategy algo ids.
def all_registry_feeds() -> frozenset[str]:
    feeds: set[str] = set()
    for spec in REGISTRY:
        feeds.update(spec.feeds)
    return frozenset(feeds)
