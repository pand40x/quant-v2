from __future__ import annotations

import pandas as pd

from app.modules.strategy.monthly_ops import (
    build_liquidity_report,
    build_macro_risk,
    build_monthly_journal,
    build_rebalance_checklist,
    build_stop_monitor,
)


def test_stop_monitor_classifies_breached_near_and_ok_names():
    picks = [
        {"rank": 1, "symbol": "STOP", "entry_price": 100.0, "stop_price": 90.0},
        {"rank": 2, "symbol": "NEAR", "entry_price": 100.0, "stop_price": 90.0},
        {"rank": 3, "symbol": "OKAY", "entry_price": 100.0, "stop_price": 90.0},
    ]
    latest = {
        "STOP": {"last_price": 89.0},
        "NEAR": {"last_price": 92.0},
        "OKAY": {"last_price": 108.0},
    }

    report = build_stop_monitor(picks, latest)

    assert report["breached_count"] == 1
    assert report["near_count"] == 1
    assert report["watch_count"] == 0
    assert [row["status"] for row in report["rows"]] == ["breached", "near", "ok"]
    assert report["rows"][0]["action"] == "Kapanış böyle kalırsa sat; parayı T+2'de PPF'e park et."


def test_rebalance_checklist_flags_missing_snapshot_and_prod_drift():
    checklist = build_rebalance_checklist(
        month="2026-06",
        opening_snapshot_available=False,
        picks_len=10,
        top_n=12,
        snapshot_date="2026-06-03",
        latest_signal_date="2026-06-05",
        drift_changed_count=3,
    )

    statuses = {item["id"]: item["status"] for item in checklist}

    assert statuses["opening_snapshot"] == "attention"
    assert statuses["basket_size"] == "attention"
    assert statuses["prod_drift"] == "attention"
    assert statuses["stop_orders"] == "manual"


def test_liquidity_report_uses_adv_and_reference_order_size():
    picks = [
        {
            "rank": 1,
            "symbol": "DEEP",
            "target_weight": 0.1,
            "features": {"avg_volume_tl": 200_000_000},
        },
        {
            "rank": 2,
            "symbol": "THIN",
            "target_weight": 0.1,
            "features": {"avg_volume_tl": 2_000_000},
        },
    ]

    report = build_liquidity_report(picks, reference_capital=1_000_000)
    by_symbol = {row["symbol"]: row for row in report["rows"]}

    assert report["high_risk_count"] == 1
    assert by_symbol["DEEP"]["risk"] == "low"
    assert by_symbol["THIN"]["risk"] == "high"
    assert by_symbol["THIN"]["order_adv_pct"] == 0.05


def test_liquidity_report_falls_back_to_price_panel_adv():
    dates = pd.date_range("2026-05-01", periods=20, freq="B")
    panel = {
        "PANEL": pd.DataFrame(
            {
                "close": [10.0] * 20,
                "volume": [20_000_000] * 20,
            },
            index=dates,
        )
    }
    picks = [{"rank": 1, "symbol": "PANEL", "target_weight": 0.1, "features": {}}]

    report = build_liquidity_report(picks, reference_capital=1_000_000, price_panel=panel)

    assert report["rows"][0]["avg_volume_tl"] == 200_000_000
    assert report["rows"][0]["risk"] == "low"


def test_macro_risk_is_indicator_not_an_auto_trade_rule():
    dates = pd.date_range("2026-01-01", periods=80, freq="B")
    benchmark = pd.DataFrame(
        {
            "close": [100.0] * 40 + list(pd.Series([100.0, 98.0, 96.0, 92.0] * 10).iloc[:40]),
            "adj_close": [100.0] * 80,
        },
        index=dates,
    )
    fx = pd.DataFrame({"close": list(pd.Series(range(80), dtype=float) / 100 + 30)}, index=dates)

    risk = build_macro_risk("BEAR", benchmark, fx)

    assert risk["level"] in {"elevated", "high"}
    assert risk["auto_trade"] is False
    assert risk["recommended_action"].startswith("Sepeti otomatik değiştirme")


def test_monthly_journal_summarizes_closed_backtest_month():
    journal = build_monthly_journal(
        "2026-05",
        [
            {"date": "2026-04-01", "ret": 0.01, "benchmark_ret": 0.02, "picks": ["A"]},
            {"date": "2026-05-04", "ret": 0.12, "benchmark_ret": 0.03, "picks": ["B", "C"]},
        ],
    )

    assert journal["status"] == "closed"
    assert journal["strategy_ret"] == 0.12
    assert journal["benchmark_ret"] == 0.03
    assert journal["excess_ret"] == 0.09
    assert journal["beat_benchmark"] is True


def test_stop_monitor_historical_close_breach_is_sticky():
    """A mid-month close below the stop means the position WAS sold — the
    monitor must say 'stopped' even after the price recovers above the stop."""
    picks = [
        {"rank": 1, "symbol": "RECOV", "entry_price": 100.0, "stop_price": 90.0,
         "entry_date": "2026-06-02"},
    ]
    latest = {"RECOV": {"last_price": 105.0}}  # bounced back above entry!
    panel = {
        "RECOV": pd.DataFrame(
            {"adj_close": [100.0, 88.0, 97.0, 105.0]},
            index=pd.DatetimeIndex(["2026-06-02", "2026-06-10", "2026-06-20", "2026-06-30"]),
        )
    }

    report = build_stop_monitor(picks, latest, price_panel=panel)

    row = report["rows"][0]
    assert row["status"] == "stopped"
    assert row["stopped_out"] is True
    assert row["stop_exit_date"] == "2026-06-10"
    assert row["stop_exit_price"] == 88.0
    assert report["stopped_count"] == 1
    assert report["breached_count"] == 0


def test_stop_monitor_entry_day_close_does_not_trigger_breach():
    """Only closes STRICTLY AFTER the entry day count — the entry close is
    the fill itself."""
    picks = [
        {"rank": 1, "symbol": "EDGE", "entry_price": 79.0, "stop_price": 80.0,
         "entry_date": "2026-06-02"},
    ]
    latest = {"EDGE": {"last_price": 95.0}}
    panel = {
        "EDGE": pd.DataFrame(
            {"adj_close": [79.0, 95.0]},
            index=pd.DatetimeIndex(["2026-06-02", "2026-06-10"]),
        )
    }

    report = build_stop_monitor(picks, latest, price_panel=panel)

    assert report["rows"][0]["status"] == "ok"
    assert report["stopped_count"] == 0


def test_stop_monitor_breach_after_month_end_is_ignored():
    """A breach months AFTER the strategy month belongs to a different
    holding — the Ocak-2025 basket must not show 'stopped 2025-06-16'."""
    picks = [
        {"rank": 1, "symbol": "LATE", "entry_price": 100.0, "stop_price": 90.0,
         "entry_date": "2025-01-03"},
    ]
    latest = {"LATE": {"last_price": 101.0}}
    panel = {
        "LATE": pd.DataFrame(
            {"adj_close": [100.0, 101.0, 85.0]},  # breach on 2025-06-16 only
            index=pd.DatetimeIndex(["2025-01-03", "2025-01-30", "2025-06-16"]),
        )
    }

    report = build_stop_monitor(
        picks, latest, price_panel=panel, window_end=pd.Timestamp("2025-02-01")
    )

    row = report["rows"][0]
    assert row["status"] == "ok"
    assert report["stopped_count"] == 0

    # Same panel WITH an in-month breach → stopped, dated inside the month.
    panel["LATE"].loc[pd.Timestamp("2025-01-20")] = 89.0
    panel["LATE"] = panel["LATE"].sort_index()
    report2 = build_stop_monitor(
        picks, latest, price_panel=panel, window_end=pd.Timestamp("2025-02-01")
    )
    assert report2["rows"][0]["status"] == "stopped"
    assert report2["rows"][0]["stop_exit_date"] == "2025-01-20"


def test_stop_monitor_current_price_is_month_bounded_adjusted_close():
    """Past-month current price = month-end ADJUSTED close from the panel,
    not a (possibly unadjusted/stale) snapshot last_price."""
    picks = [
        {"rank": 1, "symbol": "ADJ", "entry_price": 10.0, "stop_price": 9.0,
         "entry_date": "2025-01-03"},
    ]
    latest = {"ADJ": {"last_price": 38.66}}  # stale unadjusted snapshot
    panel = {
        "ADJ": pd.DataFrame(
            {"adj_close": [10.0, 10.4, 55.0]},  # 55.0 is after the month
            index=pd.DatetimeIndex(["2025-01-03", "2025-01-30", "2025-06-16"]),
        )
    }

    report = build_stop_monitor(
        picks, latest, price_panel=panel, window_end=pd.Timestamp("2025-02-01")
    )

    assert report["rows"][0]["current_price"] == 10.4
