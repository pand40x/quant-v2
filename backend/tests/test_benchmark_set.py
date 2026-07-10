from __future__ import annotations

import math

import pandas as pd

from app.modules.backtest.benchmark_set import (
    build_benchmark_set,
    equal_weight_panel_returns,
    period_hurdle_returns,
)


def _price_frame(prices: list[float], dates: list[str]) -> pd.DataFrame:
    idx = pd.to_datetime(dates)
    close = pd.Series(prices, index=idx, dtype=float)
    return pd.DataFrame(
        {
            "open": close,
            "high": close,
            "low": close,
            "close": close,
            "adj_close": close,
            "volume": 1_000_000.0,
        },
        index=idx,
    )


def test_period_hurdle_returns_scale_annual_assumption_by_days():
    periods = [(pd.Timestamp("2024-01-02"), pd.Timestamp("2024-02-01"))]

    returns = period_hurdle_returns(periods, annual_rate=0.12)

    expected = (1.12 ** (30 / 365.25)) - 1.0
    assert math.isclose(returns[0], expected, rel_tol=1e-12)


def test_equal_weight_panel_returns_averages_available_symbol_returns():
    dates = ["2024-01-02", "2024-02-01", "2024-03-01", "2024-04-01"]
    panel = {
        "AAA": _price_frame([100.0, 110.0, 121.0, 108.9], dates),
        "BBB": _price_frame([200.0, 180.0, 198.0, 198.0], dates),
    }
    periods = [(pd.Timestamp(dates[i]), pd.Timestamp(dates[i + 1])) for i in range(3)]

    returns = equal_weight_panel_returns(panel, periods)

    assert returns == [0.0, 0.1, -0.05]


def test_equal_weight_panel_returns_preserves_period_alignment_when_prices_are_missing():
    panel = {
        "AAA": _price_frame([100.0, 110.0], ["2024-02-01", "2024-03-01"]),
    }
    periods = [
        (pd.Timestamp("2024-01-02"), pd.Timestamp("2024-02-01")),
        (pd.Timestamp("2024-02-01"), pd.Timestamp("2024-03-01")),
    ]

    returns = equal_weight_panel_returns(panel, periods)

    assert returns == [None, 0.1]


def test_build_benchmark_set_compares_strategy_against_multiple_anchors():
    dates = ["2024-01-02", "2024-02-01", "2024-03-01", "2024-04-01"]
    run = {
        "strategy_id": "momentum_breakout",
        "start": dates[0],
        "end": dates[-1],
        "years": 0.25,
        "methodology": {"performance_evidence_valid": True},
        "rebalances": [
            {"date": dates[0], "enter_date": dates[0], "exit_date": dates[1],
             "ret": 0.10, "benchmark_ret": 0.04, "picks": ["AAA", "BBB"]},
            {"date": dates[1], "enter_date": dates[1], "exit_date": dates[2],
             "ret": -0.02, "benchmark_ret": 0.01, "picks": ["BBB"]},
            {"date": dates[2], "enter_date": dates[2], "exit_date": dates[3],
             "ret": 0.03, "benchmark_ret": 0.02, "picks": ["AAA"]},
        ],
        "equity_curve": [
            {"date": dates[0], "strategy": 1.0, "benchmark": 1.0},
            {"date": dates[1], "strategy": 1.1, "benchmark": 1.04},
            {"date": dates[2], "strategy": 1.078, "benchmark": 1.0504},
            {"date": dates[3], "strategy": 1.1103, "benchmark": 1.0714},
        ],
    }
    fx = _price_frame([10.0, 11.0, 10.45, 10.659], dates)
    selected_panel = {
        "AAA": _price_frame([100.0, 110.0, 121.0, 108.9], dates),
        "BBB": _price_frame([200.0, 180.0, 198.0, 198.0], dates),
    }

    out = build_benchmark_set(
        run,
        fx=fx,
        selected_panel=selected_panel,
        cash_annual=0.12,
        inflation_annual=0.20,
    )

    assert out["strategy_id"] == "momentum_breakout"
    assert out["performance_evidence_valid"] is True
    assert [item["id"] for item in out["items"]] == [
        "strategy",
        "bist100_price",
        "selected_pool_equal_weight",
        "usdtry",
        "cash_hurdle",
        "inflation_hurdle",
    ]

    bist = next(item for item in out["items"] if item["id"] == "bist100_price")
    assert bist["actual_data"] is True
    assert bist["comparison"]["beat_months"] == 2
    assert bist["comparison"]["beat_rate"] == 0.6667
    assert bist["comparison"]["excess_cagr"] == round(
        out["items"][0]["metrics"]["cagr"] - bist["metrics"]["cagr"],
        4,
    )

    selected = next(item for item in out["items"] if item["id"] == "selected_pool_equal_weight")
    assert selected["monthly_returns"] == [0.0, 0.1, -0.05]
    assert selected["comparison"]["beat_rate"] == 0.6667

    cash = next(item for item in out["items"] if item["id"] == "cash_hurdle")
    assert cash["actual_data"] is False
    assert cash["annual_assumption"] == 0.12
    assert "varsayım" in cash["note_tr"].lower()


def test_incomplete_benchmark_coverage_does_not_publish_alpha():
    dates = ["2024-01-02", "2024-02-01", "2024-03-01"]
    run = {
        "strategy_id": "momentum_breakout",
        "start": dates[0],
        "end": dates[-1],
        "years": 2 / 12,
        "methodology": {"performance_evidence_valid": False},
        "rebalances": [
            {"date": dates[0], "enter_date": dates[0], "exit_date": dates[1],
             "ret": 0.10, "benchmark_ret": 0.04, "picks": ["AAA"]},
            {"date": dates[1], "enter_date": dates[1], "exit_date": dates[2],
             "ret": 0.02, "benchmark_ret": 0.01, "picks": ["AAA"]},
        ],
    }
    fx = _price_frame([10.0, 11.0], dates[1:])

    out = build_benchmark_set(run, fx=fx)

    usdtry = next(item for item in out["items"] if item["id"] == "usdtry")
    assert usdtry["coverage"] == 0.5
    assert usdtry["comparison_valid"] is False
    assert usdtry["comparison"]["excess_total_return"] is None
    assert usdtry["comparison"]["excess_cagr"] is None
    assert out["performance_evidence_valid"] is False
