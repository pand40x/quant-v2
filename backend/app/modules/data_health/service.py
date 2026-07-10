"""Aggregation: repository probes → pure checks → HealthReport.

Thin by design — all decision logic lives in the pure checks module, so testability
sits there. service.py touches Mongo only indirectly (via repository).
"""
from __future__ import annotations

from datetime import UTC, date, datetime

from app.modules.data_health import checks, repository
from app.modules.data_health.checks import CheckContext
from app.modules.data_health.models.registry import REGISTRY, SourceSpec
from app.modules.data_health.models.report import (
    HealthReport,
    ManifestGroup,
    ManifestSource,
)
from app.modules.strategy.builtin import MOMENTUM_BREAKOUT

# Human manifest feed labels per source (derived view, kept short).
_FEEDS_TR: dict[str, list[str]] = {
    "prices": ["6 üretim faktörü", "regime", "vol_filter"],
    "fundamentals": ["Piotroski F-Skor", "Kalite-Değer-Momentum"],
    "isy_financials": ["Piotroski", "KDM (yfinance'e tercih edilir)"],
    "analyst": ["Analist Konsensüsü"],
    "foreign": ["Yabancı Akışı (gözlem)"],
    "capital_events": ["Sermaye Sulandırma (gözlem)"],
    "bank_ratios": ["Banka Kalitesi (yalnız Banka)"],
    "sectors": ["sektör eşlemesi · evren"],
    "index_membership": ["BIST-100 referans üyeliği"],
    "listing_periods": ["point-in-time geniş BIST evreni"],
    "signals": ["günlük tarama çıktısı"],
    "backtest_runs": ["Backtest Raporu"],
    "calibration_runs": ["Validasyon"],
}


def build_manifest(registry: tuple[SourceSpec, ...] = REGISTRY) -> list[ManifestGroup]:
    """Derive the human-readable 'what data is provided' manifest from the
    registry (never hand-written → cannot drift). Groups in first-seen order."""
    order: list[str] = []
    by_group: dict[str, list[ManifestSource]] = {}
    for spec in registry:
        if spec.group_tr not in by_group:
            by_group[spec.group_tr] = []
            order.append(spec.group_tr)
        by_group[spec.group_tr].append(
            ManifestSource(
                name_tr=spec.name_tr,
                collection=spec.collections[0],
                desc_tr=spec.desc_tr,
                feeds_tr=_FEEDS_TR.get(spec.id, list(spec.feeds)),
            )
        )
    return [ManifestGroup(group_tr=g, sources=by_group[g]) for g in order]


async def build_health_report(today: date | None = None) -> HealthReport:
    probes, cross, jobs = await repository.probe_all()
    universe = await repository.scoring_universe_symbols()
    sectors = await repository.sector_map()
    extra = await repository.price_extra_symbols()
    scores_summary = await repository.factor_coverage_summary()

    ctx = CheckContext(
        today=today or datetime.now(UTC).date(),
        universe=universe,
        sectors=sectors,
        extra_price_symbols=extra,
    )
    probe_by_id = {p.source_id: p for p in probes}

    # Per-source symbol coverage (fraction of that source's expected universe
    # present) → feeds the data-driven factor structural base, so a factor's
    # None-rate is judged against its upstream data gap, not assumed ≈ 0.
    coverage_by_source: dict[str, float] = {}
    for spec in REGISTRY:
        expected = checks.expected_universe_for(spec, ctx)
        if expected:
            present = len(probe_by_id[spec.id].present_symbols & expected)
            coverage_by_source[spec.id] = present / len(expected)
    base = checks.structural_base(ctx, coverage_by_source)

    # Build the missing-factor finding for each data-driven factor and route it
    # to its owning data source (PLAN §2c, scoped to data-driven factors only).
    missing_by_source: dict[str, list] = {}
    for factor in checks.DATA_DRIVEN_FACTORS:
        src_id = checks.FACTOR_SOURCE[factor]
        finding = checks.check_missing_factor_rate(factor, scores_summary, base)
        missing_by_source.setdefault(src_id, []).append(finding)

    sources = []
    for spec in REGISTRY:  # registry order → deterministic
        p = probe_by_id[spec.id]
        job = jobs.get(spec.job) if spec.job else None
        src_cross = cross if spec.id == "isy_financials" else None
        src_missing = missing_by_source.get(spec.id)
        sources.append(
            checks.build_source_health(p, spec, ctx, job, cross=src_cross, missing_findings=src_missing)
        )

    overall = checks.overall_rollup(sources)
    return HealthReport(
        generated_at=datetime.now(UTC).isoformat(),
        overall=overall,
        counts=checks.count_by_status(sources),
        scoring_universe_n=len(universe),
        sources=sources,
        manifest=build_manifest(),
    )


def feeds_match_strategy() -> bool:
    """Drift guard: every registry feed is a real strategy algo id (or a sentinel).
    Used by the service and mirrored in tests."""
    valid = (
        set(MOMENTUM_BREAKOUT.scoring_algos)
        | set(MOMENTUM_BREAKOUT.observability_algos)
        | {"pipeline", "seed"}
    )
    return checks.all_registry_feeds() <= valid
