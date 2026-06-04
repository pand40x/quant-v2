from __future__ import annotations

import pandas as pd

from app.modules.backtest.horizon import (
    _cached_pick_symbols,
    _daily_metrics,
    _horizon_rebalance_dates,
    _pick_cache_from_rebalances,
    _sleeve_path,
)


def test_horizon_rebalance_dates_keeps_only_complete_periods():
    monthly = list(pd.date_range("2026-01-01", periods=8, freq="MS"))

    out = _horizon_rebalance_dates(monthly, 3)

    assert [str(d.date()) for d in out] == ["2026-01-01", "2026-04-01", "2026-07-01"]


def test_sleeve_path_stops_once_and_stays_in_cash():
    dates = pd.date_range("2026-01-01", periods=5, freq="D")
    prices = pd.DataFrame({"adj_close": [100.0, 96.0, 89.0, 110.0, 120.0]}, index=dates)

    values, stop_date = _sleeve_path(
        prices,
        dates,
        dates[0],
        dates[-1],
        stop_loss=0.10,
        one_side_cost=0.001,
    )

    assert stop_date == "2026-01-03"
    assert values[-1] == values[2]
    assert round(float(values[-1]), 4) == 0.888


def test_daily_metrics_uses_daily_drawdown_not_period_end_only():
    dates = pd.date_range("2026-01-01", periods=4, freq="D")
    curve = pd.Series([1.0, 2.0, 1.0, 3.0], index=dates)
    benchmark = pd.Series([1.0, 1.0, 1.0, 1.0], index=dates)

    metrics = _daily_metrics(curve, benchmark)

    assert metrics["final_equity_x"] == 3.0
    assert metrics["max_drawdown"] == -0.5


def test_cached_pick_symbols_does_not_call_loader_when_date_exists():
    date = pd.Timestamp("2026-01-01")
    calls = 0

    def loader() -> list[str]:
        nonlocal calls
        calls += 1
        return ["ASELS"]

    cache = {date: ["THYAO"]}

    assert _cached_pick_symbols(cache, date, loader) == ["THYAO"]
    assert calls == 0


def test_pick_cache_from_rebalances_adds_final_exit_date():
    rebalances = [
        {"date": "2026-01-01", "picks": ["ASELS", "THYAO"]},
        {"date": "2026-02-02", "picks": ["KRDMB"]},
    ]

    dates, cache, symbols = _pick_cache_from_rebalances(rebalances, "2026-03-02")

    assert [str(d.date()) for d in dates] == ["2026-01-01", "2026-02-02", "2026-03-02"]
    assert cache[pd.Timestamp("2026-01-01")] == ["ASELS", "THYAO"]
    assert symbols == {"ASELS", "KRDMB", "THYAO"}
