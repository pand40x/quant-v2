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


def test_horizon_executes_at_t_plus_1_close():
    """Signal on day 0 → fill at day 1's close, not day 0's (look-ahead fix).

    Bench calendar has 6 daily bars; two signal dates (day 0 and day 3).
    The symbol jumps +10% overnight after the signal day — the old same-day
    fill would capture that jump, the t+1 fill must NOT.
    """
    from app.modules.backtest.horizon import _run_horizon_with_panel

    days = pd.date_range("2026-01-05", periods=6, freq="D")
    bench = pd.DataFrame({"adj_close": [100.0] * 6}, index=days)
    # Day:     0      1      2      3      4      5
    sym = pd.DataFrame({"adj_close": [100.0, 110.0, 111.0, 112.0, 113.0, 114.0]}, index=days)
    panel = {"XU100": bench, "AAA": sym}

    result = _run_horizon_with_panel(
        panel,
        sector_of={},
        candidates=[],
        monthly_rebal=[days[0], days[3]],
        horizon_months=1,
        stop_loss=None,
        pick_cache={days[0]: ["AAA"], days[3]: ["AAA"]},
    )

    from app.core.config import settings

    period = result["last_period"] or {}
    # Entry = day 1 close (110), exit = day 4 close (113) — the +10% overnight
    # jump after the signal day must NOT be captured.
    one_side = settings.backtest_slippage_bps / 10_000.0
    expected = 113.0 / 110.0 - 1.0 - 2 * one_side
    assert abs(period["ret"] - expected) < 1e-9
    assert period["date"] == "2026-01-06"      # execution day, not signal day
    assert period["exit_date"] == "2026-01-09"


def test_next_trading_day_skips_to_strictly_later_bar():
    from app.modules.backtest.engine import _next_trading_day

    cal = pd.DatetimeIndex(["2026-01-05", "2026-01-06", "2026-01-08"])
    assert str(_next_trading_day(cal, pd.Timestamp("2026-01-06")).date()) == "2026-01-08"
    assert _next_trading_day(cal, pd.Timestamp("2026-01-08")) is None
