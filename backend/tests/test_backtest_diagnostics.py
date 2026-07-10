from __future__ import annotations

import math

import pandas as pd

from app.domain.enums import Regime
from app.modules.backtest.diagnostics import (
    build_diagnostics_payload,
    candidate_regime_report,
    candidate_regime_tests,
    classify_regime_candidate,
    compound_returns,
    diagnose_underperform_cause,
    rebalance_diagnostic_fields,
    rebalance_verdict,
    top_factor_scores,
)


def _price_frame(values: list[float]) -> pd.DataFrame:
    idx = pd.date_range("2024-01-01", periods=len(values), freq="B")
    close = pd.Series(values, index=idx, dtype=float)
    return pd.DataFrame(
        {
            "open": close,
            "high": close * 1.01,
            "low": close * 0.99,
            "close": close,
            "adj_close": close,
            "volume": 1_000_000.0,
        },
        index=idx,
    )


def test_rebalance_verdict_matches_phase4_thresholds():
    assert rebalance_verdict(-0.11, -0.01) == "disaster"
    assert rebalance_verdict(0.01, 0.10) == "disaster"
    assert rebalance_verdict(-0.01, 0.01) == "bad"
    assert rebalance_verdict(0.03, 0.01) == "good"
    assert rebalance_verdict(0.11, 0.02) == "excellent"
    assert rebalance_verdict(0.015, 0.010) == "neutral"


def test_rebalance_diagnostic_fields_are_engine_ready():
    fields = rebalance_diagnostic_fields(0.03, 0.01, Regime.BULL)
    assert fields == {
        "regime": "BULL",
        "excess": 0.02,
        "beat_benchmark": True,
        "verdict": "good",
    }


def test_compound_returns_handles_empty_and_regular_series():
    assert compound_returns([]) == 0.0
    assert math.isclose(compound_returns([0.10, -0.05]), 0.045)


def test_build_diagnostics_payload_summarizes_month_year_and_regime():
    run = {
        "strategy_id": "momentum_breakout",
        "start": "2024-01-02",
        "end": "2025-02-03",
        "rebalances": [
            {"date": "2024-01-02", "ret": 0.10, "benchmark_ret": 0.05, "regime": "BULL", "picks": ["AAA"]},
            {"date": "2024-02-01", "ret": -0.03, "benchmark_ret": -0.01, "regime": "BEAR", "picks": ["BBB"]},
            {"date": "2025-01-02", "ret": 0.04, "benchmark_ret": 0.08, "regime": "BULL", "picks": ["CCC"]},
        ],
    }

    out = build_diagnostics_payload(run)

    assert out["summary"]["months"] == 3
    assert out["summary"]["beat_rate"] == round(1 / 3, 4)
    assert out["summary"]["strategy_total_return"] == 0.1097
    assert out["summary"]["benchmark_total_return"] == 0.1227
    assert out["monthly"][0]["beat_benchmark"] is True
    assert out["monthly"][1]["verdict"] == "bad"
    assert out["monthly"][2]["excess"] == -0.04

    y2024 = next(row for row in out["yearly"] if row["year"] == 2024)
    assert y2024["months"] == 2
    assert y2024["beat_rate"] == 0.5
    assert y2024["strategy_return"] == 0.067
    assert y2024["benchmark_return"] == 0.0395

    bull = next(row for row in out["regimes"] if row["regime"] == "BULL")
    assert bull["months"] == 2
    assert bull["beat_rate"] == 0.5
    assert bull["avg_excess"] == 0.005


def test_build_diagnostics_payload_infers_missing_baseline_regime_from_benchmark():
    benchmark = _price_frame([100 + i * 0.5 for i in range(260)])
    run = {
        "strategy_id": "momentum_breakout",
        "start": str(benchmark.index[-1].date()),
        "end": str(benchmark.index[-1].date()),
        "rebalances": [
            {
                "date": str(benchmark.index[-1].date()),
                "ret": 0.02,
                "benchmark_ret": 0.01,
                "picks": ["AAA"],
            },
        ],
    }

    out = build_diagnostics_payload(run, benchmark)

    assert out["monthly"][0]["regime"] == "BULL"
    assert out["regimes"][0]["regime"] == "BULL"
    assert out["regime_candidates"][0]["agreement_rate"] == 1.0


def test_build_diagnostics_payload_embeds_candidate_regimes_per_month():
    benchmark = _price_frame([100 + i * 0.5 for i in range(260)])
    run = {
        "strategy_id": "momentum_breakout",
        "start": str(benchmark.index[-1].date()),
        "end": str(benchmark.index[-1].date()),
        "rebalances": [
            {"date": str(benchmark.index[-1].date()), "ret": 0.02, "benchmark_ret": 0.01, "picks": ["AAA"]},
        ],
    }

    out = build_diagnostics_payload(run, benchmark)

    embedded = out["monthly"][0]["candidate_regimes"]
    assert set(embedded.keys()) == {"trend_strength", "stress_drawdown"}
    # Embedded per-month label feeds the aggregate distribution the frontend windows.
    candidate = next(c for c in out["regime_candidates"] if c["candidate"] == "trend_strength")
    assert candidate["distribution"].get(embedded["trend_strength"]) == 1


def test_build_diagnostics_payload_without_benchmark_has_empty_candidate_regimes():
    run = {
        "strategy_id": "momentum_breakout",
        "start": "2024-01-02",
        "end": "2024-01-02",
        "rebalances": [
            {"date": "2024-01-02", "ret": 0.01, "benchmark_ret": 0.0, "regime": "BULL", "picks": ["AAA"]},
        ],
    }

    out = build_diagnostics_payload(run)

    assert out["monthly"][0]["candidate_regimes"] == {}
    assert out["regime_candidates"] == []


def test_candidate_regime_classifiers_detect_trend_and_stress():
    bull = _price_frame([100 + i * 0.5 for i in range(260)])
    bear = _price_frame([140 - i * 0.08 for i in range(260)])
    panic = _price_frame([200.0] * 220 + [190.0, 180.0, 160.0, 130.0, 120.0] + [118.0] * 35)
    fx = _price_frame([30.0] * 240 + [30.0, 31.4, 29.8, 32.0, 30.1] + [31.0] * 15)

    assert classify_regime_candidate("trend_strength", bull) == Regime.BULL
    assert classify_regime_candidate("trend_strength", bear) == Regime.BEAR
    assert classify_regime_candidate("stress_drawdown", panic, fx) == Regime.PANIC


def test_candidate_regime_report_compares_against_baseline_rows():
    panel = _price_frame([100 + i * 0.4 for i in range(260)])
    rows = [
        {"date": str(panel.index[-2].date()), "regime": "BULL"},
        {"date": str(panel.index[-1].date()), "regime": "BEAR"},
    ]

    report = candidate_regime_report(rows, panel, candidates=("trend_strength",))

    assert report[0]["candidate"] == "trend_strength"
    assert report[0]["months"] == 2
    assert report[0]["agreement_rate"] == 0.5
    assert report[0]["distribution"]["BULL"] == 2


def test_candidate_regime_tests_include_performance_and_divergence_rows():
    panel = _price_frame([100 + i * 0.4 for i in range(260)])
    rows = [
        {
            "date": str(panel.index[-2].date()),
            "regime": "BULL",
            "strategy_ret": 0.02,
            "benchmark_ret": 0.01,
            "excess": 0.01,
            "beat_benchmark": True,
            "verdict": "neutral",
            "picks": ["AAA"],
        },
        {
            "date": str(panel.index[-1].date()),
            "regime": "BEAR",
            "strategy_ret": -0.02,
            "benchmark_ret": 0.01,
            "excess": -0.03,
            "beat_benchmark": False,
            "verdict": "bad",
            "picks": ["BBB"],
        },
    ]

    report = candidate_regime_tests(rows, panel, candidates=("trend_strength",))

    assert report[0]["candidate"] == "trend_strength"
    assert report[0]["agreement_rate"] == 0.5
    assert report[0]["regimes"][0]["regime"] == "BULL"
    assert report[0]["regimes"][0]["months"] == 2
    assert report[0]["divergences"][0]["date"] == str(panel.index[-1].date())
    assert report[0]["divergences"][0]["baseline_regime"] == "BEAR"
    assert report[0]["divergences"][0]["candidate_regime"] == "BULL"


def test_diagnose_underperform_cause_identifies_common_patterns():
    assert diagnose_underperform_cause(
        {"strategy_ret": 0.05, "benchmark_ret": 0.18, "excess": -0.13},
        [{"symbol": "AAA", "ret": -0.10}, {"symbol": "BBB", "ret": 0.20}],
    ) == "benchmark_rally_lag"
    assert diagnose_underperform_cause(
        {"strategy_ret": -0.06, "benchmark_ret": -0.01, "excess": -0.05},
        [{"symbol": "AAA", "ret": -0.08}, {"symbol": "BBB", "ret": -0.07}, {"symbol": "CCC", "ret": 0.02}],
    ) == "broad_pick_drawdown"
    assert diagnose_underperform_cause(
        {"strategy_ret": 0.01, "benchmark_ret": 0.05, "excess": -0.04},
        [{"symbol": "AAA", "ret": -0.24}, {"symbol": "BBB", "ret": 0.18}],
    ) == "single_name_drag"


def test_top_factor_scores_can_filter_to_scoring_algorithms():
    scores = {"dilution_flag": 100.0, "momentum_12_1": 80.0, "trend_leaders": 60.0}
    assert top_factor_scores(scores, n=2, allowed={"momentum_12_1", "trend_leaders"}) == [
        {"algo": "momentum_12_1", "avg_score": 80.0},
        {"algo": "trend_leaders", "avg_score": 60.0},
    ]


def test_metrics_max_drawdown_measures_from_initial_capital():
    from app.modules.backtest.metrics import metrics_from_monthly, sortino_calmar

    # Drawdown starting at period 1 must be measured from capital (1.0).
    m = metrics_from_monthly([-0.20, 0.30], years=1.0)
    assert m["max_drawdown"] == -0.2

    sc = sortino_calmar([-0.20, 0.30], years=1.0)
    assert sc["calmar"] != 0.0  # was zeroed when max_dd read 0.0
    assert sc["downside_dev_annual"] == 0.4899
    assert sc["sortino"] == 1.225
