from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.modules.backtest.calibration import Frame
from app.modules.backtest.experiments import (
    evaluate_variant,
    generate_candidate_specs,
    period_returns_variant,
    robust_decision,
    summarize_variant,
    weights_with_multipliers,
)


def _frame(third_ret: float = 0.05) -> Frame:
    scores = np.array(
        [
            [90.0],
            [80.0],
            [70.0],
        ],
        dtype=float,
    )
    return Frame(
        date=pd.Timestamp("2024-01-01"),
        regime="BULL",
        scores=scores,
        atr_pct=np.array([2.0, 5.5, 2.0], dtype=float),
        sector_codes=np.array([0, 1, 2], dtype=int),
        symbol_codes=np.array([0, 1, 2], dtype=int),
        fwd_ret=np.array([0.10, -0.40, third_ret], dtype=float),
        bench_ret=0.02,
        symbols=("AAA", "BBB", "CCC"),
    )


def test_period_returns_variant_can_exclude_high_atr_drag():
    w = np.array([1.0], dtype=float)
    base, _ = period_returns_variant([_frame()], w, top_n=2, cap=2)
    filtered, _ = period_returns_variant([_frame()], w, top_n=2, cap=2, atr_exclude_above=5.0)

    assert base == [pytest.approx(-0.15)]
    assert filtered == [pytest.approx(0.075)]


def test_period_returns_variant_supports_buy_threshold_and_soft_atr_penalty():
    w = np.array([1.0], dtype=float)

    thresholded, _ = period_returns_variant([_frame()], w, top_n=3, cap=3, buy_threshold=85.0)
    penalized, _ = period_returns_variant(
        [_frame()],
        w,
        top_n=2,
        cap=2,
        atr_penalty_above=5.0,
        atr_penalty_per_pct=40.0,
    )

    assert thresholded == [pytest.approx(0.10)]
    assert penalized == [pytest.approx(0.075)]


def test_summarize_variant_reports_benchmark_beat_and_excess():
    summary = summarize_variant("demo", [0.10, -0.02, 0.03], [0.05, 0.01, 0.04], years=0.25)

    assert summary["variant"] == "demo"
    assert summary["beat_rate"] == round(1 / 3, 4)
    assert summary["underperform_months"] == 2
    assert summary["avg_excess"] == 0.0033
    assert summary["worst_excess"] == -0.03


def test_evaluate_variant_supports_top_n_diversification():
    frames = [_frame(third_ret=0.50)]
    w = np.array([1.0], dtype=float)

    top2 = evaluate_variant("top2", frames, w, top_n=2, cap=2)
    top3 = evaluate_variant("top3", frames, w, top_n=3, cap=2)

    assert top3["metrics"]["total_return"] > top2["metrics"]["total_return"]


def test_weights_with_multipliers_normalizes_and_tilts_named_factors():
    ids = ["momentum_12_1", "short_momentum_3_1", "trend_leaders"]
    w = np.array([0.5, 0.3, 0.2], dtype=float)

    tilted = weights_with_multipliers(
        ids,
        w,
        {"short_momentum_3_1": 0.5, "trend_leaders": 2.0},
    )

    assert tilted.sum() == pytest.approx(w.sum())
    assert tilted[1] < w[1]
    assert tilted[2] > w[2]


def test_robust_decision_rejects_full_window_only_wins():
    full_win_test_loss = robust_decision(
        full_delta={"sharpe": 0.35, "cagr": 0.20, "max_drawdown": 0.01, "worst_excess": 0.01, "underperform_months": -1},
        test_delta={"sharpe": -0.05, "cagr": 0.03, "max_drawdown": 0.01, "worst_excess": 0.01, "underperform_months": -1},
        fold_deltas=[
            {"sharpe": 0.20, "max_drawdown": 0.01},
            {"sharpe": 0.10, "max_drawdown": 0.01},
            {"sharpe": 0.05, "max_drawdown": 0.01},
        ],
    )
    weak_folds = robust_decision(
        full_delta={"sharpe": 0.35, "cagr": 0.20, "max_drawdown": 0.01, "worst_excess": 0.01, "underperform_months": -1},
        test_delta={"sharpe": 0.20, "cagr": 0.03, "max_drawdown": 0.01, "worst_excess": 0.01, "underperform_months": -1},
        fold_deltas=[
            {"sharpe": -0.10, "max_drawdown": 0.01},
            {"sharpe": 0.05, "max_drawdown": 0.01},
            {"sharpe": -0.30, "max_drawdown": -0.01},
        ],
    )
    worse_full_problem = robust_decision(
        full_delta={"sharpe": 0.35, "cagr": 0.20, "max_drawdown": 0.01, "worst_excess": 0.01, "underperform_months": 1},
        test_delta={"sharpe": 0.20, "cagr": 0.03, "max_drawdown": 0.01, "worst_excess": 0.01, "underperform_months": -1},
        fold_deltas=[
            {"sharpe": 0.20, "max_drawdown": 0.01},
            {"sharpe": 0.05, "max_drawdown": 0.00},
            {"sharpe": -0.03, "max_drawdown": -0.01},
        ],
    )
    robust = robust_decision(
        full_delta={"sharpe": 0.35, "cagr": 0.20, "max_drawdown": 0.01, "worst_excess": 0.01, "underperform_months": -1},
        test_delta={"sharpe": 0.20, "cagr": 0.03, "max_drawdown": 0.01, "worst_excess": 0.01, "underperform_months": -1},
        fold_deltas=[
            {"sharpe": 0.20, "max_drawdown": 0.01},
            {"sharpe": 0.05, "max_drawdown": 0.00},
            {"sharpe": -0.03, "max_drawdown": -0.01},
        ],
    )

    assert full_win_test_loss["adopt"] is False
    assert weak_folds["adopt"] is False
    assert worse_full_problem["adopt"] is False
    assert "full_problem_not_worse" in worse_full_problem["failed_checks"]
    assert robust["screen_pass"] is True
    assert robust["adopt"] is False
    assert "multiple_testing" in robust["adoption_blocker"]


def test_generate_candidate_specs_covers_wide_search_families():
    specs = generate_candidate_specs()
    families = {spec.family for spec in specs}

    assert len(specs) >= 150
    assert {
        "selection_grid",
        "tail_guard",
        "factor_tilt",
        "wake_up_tilt",
        "quality_lowvol_sleeve",
    } <= families
