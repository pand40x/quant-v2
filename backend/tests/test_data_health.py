"""Data-health pure check logic — DB-free (inject SourceProbe/CheckContext fixtures).

Mirrors PLAN-DATA-HEALTH §6 test cases. repository/service need Mongo and follow
the existing convention of not being unit-tested.
"""
from datetime import date, datetime, timedelta

import pytest

from app.modules.data_health.checks import (
    CheckContext,
    SourceProbe,
    build_source_health,
    check_coverage,
    check_cross_validation,
    check_existence,
    check_freshness,
    check_job_run,
    check_missing_factor_rate,
    check_pit_present,
    check_pit_sanity,
    check_schema_range,
    expected_universe_for,
    overall_rollup,
    rollup,
    structural_base,
)
from app.modules.data_health.models.registry import REGISTRY, spec_by_id
from app.modules.data_health.models.report import Finding, JobRunView, SourceHealth, Status
from app.modules.data_health.service import build_manifest, feeds_match_strategy

TODAY = date(2026, 6, 2)


def _dt(d: str) -> datetime:
    return datetime.fromisoformat(d)


def _probe(**kw) -> SourceProbe:
    base = dict(
        source_id=kw.pop("source_id", "x"),
        exists=True,
        count=kw.pop("count", 100),
        present_symbols=kw.pop("present_symbols", frozenset()),
        latest_date=kw.pop("latest_date", _dt("2026-05-31")),
        range_violations=kw.pop("range_violations", 0),
        range_checked=kw.pop("range_checked", 100),
        pit_null=kw.pop("pit_null", 0),
        pit_future_or_inverted=kw.pop("pit_future_or_inverted", 0),
    )
    base.update(kw)
    return SourceProbe(**base)


def _ctx(universe=None, sectors=None, extra=None) -> CheckContext:
    universe = universe if universe is not None else frozenset({f"S{i}" for i in range(100)})
    sectors = sectors if sectors is not None else {}
    return CheckContext(
        today=TODAY, universe=universe, sectors=sectors,
        extra_price_symbols=extra or frozenset(),
    )


# ----------------------------- existence / coverage ----------------------------- #
def test_existence_red_when_empty():
    assert check_existence(_probe(exists=False, count=0)).status is Status.RED


def test_existence_green_when_present():
    assert check_existence(_probe(count=343360)).status is Status.GREEN


def test_coverage_green_at_full():
    exp = frozenset({f"S{i}" for i in range(100)})
    f = check_coverage(_probe(present_symbols=exp), exp)
    assert f.status is Status.GREEN and f.metric == 1.0


def test_coverage_amber_at_85pct():
    exp = frozenset({f"S{i}" for i in range(100)})
    present = frozenset({f"S{i}" for i in range(85)})
    assert check_coverage(_probe(present_symbols=present), exp).status is Status.AMBER


def test_coverage_red_below_80pct():
    exp = frozenset({f"S{i}" for i in range(100)})
    present = frozenset({f"S{i}" for i in range(70)})
    assert check_coverage(_probe(present_symbols=present), exp).status is Status.RED


def test_coverage_payda_excludes_banks_for_fundamentals():
    # 100 symbols, 10 banks: fundamentals expected = 90 non-bank. Present = those 90.
    sectors = {f"S{i}": ("Banka" if i < 10 else "Sanayi") for i in range(100)}
    ctx = _ctx(sectors=sectors)
    spec = spec_by_id("fundamentals")
    expected = expected_universe_for(spec, ctx)
    assert len(expected) == 90 and all(not s.startswith("S0") for s in expected if s in ("S0",))
    present = frozenset(f"S{i}" for i in range(10, 100))  # all non-banks present
    assert check_coverage(_probe(present_symbols=present), expected).status is Status.GREEN


def test_coverage_bank_ratios_uses_bank_universe():
    sectors = {f"S{i}": ("Banka" if i < 10 else "Sanayi") for i in range(100)}
    ctx = _ctx(sectors=sectors)
    expected = expected_universe_for(spec_by_id("bank_ratios"), ctx)
    assert len(expected) == 10  # bank universe, not 100


# --------------------------------- freshness --------------------------------- #
def test_freshness_green_within_threshold():
    f = check_freshness(_probe(latest_date=_dt("2026-05-31")), spec_by_id("prices"), TODAY)
    assert f.status is Status.GREEN and f.metric == 2.0


def test_freshness_amber_between():
    f = check_freshness(_probe(latest_date=_dt("2026-05-27")), spec_by_id("prices"), TODAY)
    assert f.status is Status.AMBER and f.metric == 6.0


def test_freshness_red_stale():
    f = check_freshness(_probe(latest_date=_dt("2026-05-23")), spec_by_id("prices"), TODAY)
    assert f.status is Status.RED and f.metric == 10.0


def test_freshness_skipped_for_static_seed():
    assert check_freshness(_probe(), spec_by_id("sectors"), TODAY).status is Status.SKIPPED


def test_freshness_weekend_tolerance():
    # Friday close 2026-05-29, "today" Monday 2026-06-01 → 3 days ≤ 4 → GREEN.
    f = check_freshness(_probe(latest_date=_dt("2026-05-29")), spec_by_id("prices"), date(2026, 6, 1))
    assert f.status is Status.GREEN and f.metric == 3.0


# ------------------------------- schema / range ------------------------------- #
def test_schema_range_green_when_clean():
    assert check_schema_range(_probe(range_violations=0, range_checked=1000),
                              spec_by_id("prices")).status is Status.GREEN


def test_schema_range_amber_small_violation():
    f = check_schema_range(_probe(range_violations=15, range_checked=1000), spec_by_id("prices"))
    assert f.status is Status.AMBER  # 1.5% ≤ 2%


def test_schema_range_red_many_violations():
    f = check_schema_range(_probe(range_violations=50, range_checked=1000), spec_by_id("prices"))
    assert f.status is Status.RED  # 5% > 2%


def test_foreign_ratio_out_of_0_100_flags():
    # Probe-level: a foreign_ratio=140 row is counted as a violation by repository;
    # here we assert the check treats any violation>2% as RED / >0 as AMBER.
    f = check_schema_range(_probe(range_violations=1, range_checked=1000), spec_by_id("foreign"))
    assert f.status is Status.AMBER and f.metric is not None


def test_price_nonpositive_flags_red():
    f = check_schema_range(_probe(range_violations=100, range_checked=1000), spec_by_id("prices"))
    assert f.status is Status.RED


def test_bank_ratio_fraction_bounds_red():
    # Many CAR=17 (raw % not fraction) rows → high violation fraction → RED.
    f = check_schema_range(_probe(range_violations=10, range_checked=17), spec_by_id("bank_ratios"))
    assert f.status is Status.RED


# ------------------------------------ PIT ------------------------------------ #
def test_pit_present_green_all_stamped():
    f = check_pit_present(_probe(count=100, pit_null=0), spec_by_id("isy_financials"))
    assert f.status is Status.GREEN


def test_pit_present_amber_some_null():
    f = check_pit_present(_probe(count=100, pit_null=4), spec_by_id("isy_financials"))
    assert f.status is Status.AMBER  # 4% ≤ 5%


def test_pit_present_red_many_null():
    f = check_pit_present(_probe(count=100, pit_null=10), spec_by_id("isy_financials"))
    assert f.status is Status.RED  # 10% > 5%


def test_pit_present_skipped_when_no_pit_field():
    assert check_pit_present(_probe(), spec_by_id("prices")).status is Status.SKIPPED


def test_pit_sanity_red_future_or_inverted():
    f = check_pit_sanity(_probe(pit_future_or_inverted=3), spec_by_id("isy_financials"))
    assert f.status is Status.RED


def test_pit_sanity_green_when_consistent():
    f = check_pit_sanity(_probe(pit_future_or_inverted=0), spec_by_id("isy_financials"))
    assert f.status is Status.GREEN


def test_pit_sanity_skipped_for_capital_events():
    # event_date may legitimately be in the future (announced dividends).
    f = check_pit_sanity(_probe(pit_future_or_inverted=5), spec_by_id("capital_events"))
    assert f.status is Status.SKIPPED


# -------------------------- missing-factor rate (C7) -------------------------- #
def test_missing_factor_green_at_structural_base():
    # piotroski None-rate == its data-gap base → GREEN.
    summary = {"piotroski_fscore": {"none": 10, "total": 100}}
    base = {"piotroski_fscore": 0.10}
    assert check_missing_factor_rate("piotroski_fscore", summary, base).status is Status.GREEN


def test_missing_factor_red_above_base():
    # None-rate far above the data-gap base (a transform/wiring bug) → RED.
    summary = {"foreign_flow": {"none": 40, "total": 100}}
    base = {"foreign_flow": 0.0}
    assert check_missing_factor_rate("foreign_flow", summary, base).status is Status.RED


def test_missing_factor_skipped_when_no_data():
    assert check_missing_factor_rate("analyst_consensus", {}, {}).status is Status.SKIPPED


def test_dilution_flag_base_tracks_event_source_coverage():
    # Event-only storage has no checked-clean marker, so its source gap is the
    # expected None-rate rather than being silently treated as a clean score.
    base = structural_base(_ctx(), {"capital_events": 0.99})
    summary = {"dilution_flag": {"none": 0, "total": 100}}
    assert check_missing_factor_rate("dilution_flag", summary, base).status is Status.GREEN
    assert base["dilution_flag"] == pytest.approx(0.01)


def test_bank_quality_nonbank_none_is_expected():
    # 100 symbols, 10 banks → bank_quality base = 0.90; None-rate 0.90 → GREEN.
    sectors = {f"S{i}": ("Banka" if i < 10 else "Sanayi") for i in range(100)}
    base = structural_base(_ctx(sectors=sectors), {"bank_ratios": 1.0})
    summary = {"bank_quality": {"none": 90, "total": 100}}
    assert check_missing_factor_rate("bank_quality", summary, base).status is Status.GREEN
    assert abs(base["bank_quality"] - 0.90) < 1e-9


def test_missing_factor_base_reflects_upstream_coverage():
    # analyst coverage 28% → 72% data gap → None-rate ~72% is EXPECTED (GREEN).
    base = structural_base(_ctx(), {"analyst": 0.28})
    summary = {"analyst_consensus": {"none": 72, "total": 100}}
    assert check_missing_factor_rate("analyst_consensus", summary, base).status is Status.GREEN
    assert abs(base["analyst_consensus"] - 0.72) < 1e-9


# ----------------------------- cross-validation ----------------------------- #
def test_cross_val_green_small_drift():
    f = check_cross_validation({"total_assets": 0.05, "net_income": 0.05, "n_common": 100})
    assert f.status is Status.GREEN


def test_cross_val_amber_moderate():
    f = check_cross_validation({"total_assets": 0.07, "net_income": 0.20, "n_common": 100})
    assert f.status is Status.AMBER


def test_cross_val_red_large():
    f = check_cross_validation({"total_assets": 0.40, "net_income": 0.10, "n_common": 100})
    assert f.status is Status.RED


def test_cross_val_skipped_few_common():
    assert check_cross_validation({"total_assets": 0.0, "net_income": 0.0, "n_common": 3}).status is Status.SKIPPED


# ----------------------------- job-run (cron) ----------------------------- #
# JobRun vocab (modules/ops): ok | fail | skipped | running.
def _job(status="ok", age_days=1, job="ingest-prices"):
    ts = (TODAY - timedelta(days=age_days)).isoformat()
    return JobRunView(job=job, started_at=ts, finished_at=ts, status=status, rows=263, error=None)


def test_job_run_green_recent_ok():
    assert check_job_run(_job(age_days=1), spec_by_id("prices"), TODAY).status is Status.GREEN


def test_job_run_red_last_failed():
    # fail → RED (a hard failure, not a deliberate skip).
    assert check_job_run(_job(status="fail"), spec_by_id("prices"), TODAY).status is Status.RED


def test_job_run_amber_last_skipped():
    # skipped → AMBER (intentional upstream skip, not a defect).
    assert check_job_run(_job(status="skipped"), spec_by_id("prices"), TODAY).status is Status.AMBER


def test_job_run_unknown_no_record():
    # no job_runs record (never ran) → defensive UNKNOWN, never crash/RED.
    assert check_job_run(None, spec_by_id("prices"), TODAY).status is Status.UNKNOWN


def test_job_run_red_stale_running_zombie():
    # running but past 2× the freshness bound → stale zombie → RED.
    assert check_job_run(_job(status="running", age_days=20), spec_by_id("prices"), TODAY).status is Status.RED


def test_job_run_red_ok_too_old():
    # ok but > 2× the 4d freshness amber bound → RED.
    assert check_job_run(_job(age_days=20), spec_by_id("prices"), TODAY).status is Status.RED


def test_job_run_skipped_seed_no_job():
    assert check_job_run(None, spec_by_id("sectors"), TODAY).status is Status.SKIPPED


# ----------------------------------- rollup ----------------------------------- #
def test_rollup_takes_worst():
    fs = [
        Finding("existence", Status.GREEN, ""),
        Finding("coverage", Status.AMBER, ""),
        Finding("freshness", Status.GREEN, ""),
    ]
    assert rollup(fs) is Status.AMBER


def test_rollup_existence_red_forces_red():
    fs = [Finding("existence", Status.RED, ""), Finding("coverage", Status.GREEN, "")]
    assert rollup(fs) is Status.RED


def test_rollup_pit_sanity_red_forces_red():
    fs = [
        Finding("existence", Status.GREEN, ""),
        Finding("coverage", Status.GREEN, ""),
        Finding("pit_sanity", Status.RED, ""),
    ]
    assert rollup(fs) is Status.RED


def test_rollup_skipped_unknown_neutral():
    fs = [Finding("freshness", Status.SKIPPED, ""), Finding("job_run", Status.UNKNOWN, "")]
    assert rollup(fs) is Status.UNKNOWN  # never fake GREEN


def _sh(role, status):
    return SourceHealth(
        source_id="x", name_tr="x", role=role, status=status, collections=[], feeds=[],
        ingest_cmd="", last_updated=None, coverage_pct=None, expected_n=None, present_n=None,
        pit_field=None, last_job=None, findings=[],
    )


def test_overall_red_if_any_input_red():
    assert overall_rollup([_sh("input", Status.RED), _sh("input", Status.GREEN)]) is Status.RED


def test_overall_amber_if_input_amber_no_red():
    assert overall_rollup([_sh("input", Status.AMBER), _sh("input", Status.GREEN)]) is Status.AMBER


def test_overall_output_stale_does_not_force_red():
    # output RED → overall at most AMBER (data health = input health).
    out = overall_rollup([_sh("input", Status.GREEN), _sh("output", Status.RED)])
    assert out is Status.AMBER


def test_overall_green_all_inputs_green():
    out = overall_rollup([
        _sh("input", Status.GREEN), _sh("seed", Status.SKIPPED), _sh("output", Status.SKIPPED),
    ])
    assert out is Status.GREEN


# ----------------------------- determinism / manifest ----------------------------- #
def test_sources_in_registry_order():
    # build_source_health preserves registry id; service iterates REGISTRY in order.
    ids = [s.id for s in REGISTRY]
    ctx = _ctx()
    built = [
        build_source_health(_probe(source_id=s.id), s, ctx, None).source_id for s in REGISTRY
    ]
    assert built == ids


def test_manifest_derived_from_registry():
    groups = build_manifest(REGISTRY)
    manifest_names = {src.name_tr for g in groups for src in g.sources}
    registry_names = {s.name_tr for s in REGISTRY}
    assert manifest_names == registry_names  # no hand-sync needed


def test_feeds_match_strategy_algos():
    # Every registry feed is a real strategy algo id (or sentinel) — drift guard.
    assert feeds_match_strategy()


# ----------------------------- build_source_health integration ----------------------------- #
def test_build_source_health_existence_red_skips_rest():
    ctx = _ctx()
    sh = build_source_health(_probe(source_id="prices", exists=False, count=0),
                             spec_by_id("prices"), ctx, None)
    assert sh.status is Status.RED
    # All non-existence checks are neutralised (SKIPPED), except job_run which is
    # defensively UNKNOWN when job_runs is absent. None of them degrade status.
    non_existence = [f for f in sh.findings if f.check_id != "existence"]
    assert all(f.status in (Status.SKIPPED, Status.UNKNOWN) for f in non_existence)


def test_build_source_health_green_path():
    exp = frozenset({f"S{i}" for i in range(100)})
    ctx = _ctx(universe=exp, extra=frozenset({"XU100", "USDTRY"}))
    present = exp | {"XU100", "USDTRY"}
    sh = build_source_health(
        _probe(source_id="prices", present_symbols=present, latest_date=_dt("2026-05-31")),
        spec_by_id("prices"), ctx, _job(),
    )
    assert sh.status is Status.GREEN
    assert sh.coverage_pct == 1.0
