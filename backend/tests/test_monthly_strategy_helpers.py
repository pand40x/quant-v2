from __future__ import annotations

from datetime import datetime

import pandas as pd
import pytest

from app.api.routes import _no_store_json
from app.modules.strategy.monthly_service import (
    InvalidStrategyMonth,
    apply_t_plus_1_fill,
    build_stop_evidence,
    month_bounds,
    monthly_strategy_pick,
    same_day,
)


def test_month_bounds_accepts_year_month():
    start, end = month_bounds("2026-06", datetime(2026, 5, 29))

    assert start.strftime("%Y-%m-%d") == "2026-06-01"
    assert end.strftime("%Y-%m-%d") == "2026-07-01"


def test_month_bounds_defaults_to_latest_month():
    start, end = month_bounds(None, datetime(2026, 6, 3))

    assert start.strftime("%Y-%m-%d") == "2026-06-01"
    assert end.strftime("%Y-%m-%d") == "2026-07-01"


def test_month_bounds_rejects_invalid_month():
    with pytest.raises(InvalidStrategyMonth):
        month_bounds("2026-13", datetime(2026, 6, 3))


def test_same_day_ignores_intraday_time():
    assert same_day(datetime(2026, 6, 3, 10, 30), datetime(2026, 6, 3, 18, 10))
    assert not same_day(datetime(2026, 6, 3), datetime(2026, 6, 4))


def test_monthly_strategy_pick_uses_supplied_weight_and_stop():
    pick = monthly_strategy_pick(
        {"symbol": "ASELS", "last_price": 100.0}, rank=1, target_weight=0.1234567
    )

    assert pick["rank"] == 1
    assert pick["target_weight"] == 0.123457
    assert pick["entry_price"] == 100.0
    assert pick["stop_price"] == 90.0


def test_no_store_json_disables_strategy_response_cache():
    response = _no_store_json({"ok": True})

    assert response.headers["cache-control"] == "no-store, max-age=0"
    assert response.headers["pragma"] == "no-cache"
    assert response.headers["expires"] == "0"


# ── t+1 fill re-anchoring ────────────────────────────────────────────────────

def _panel_df(days: list[str], closes: list[float]):
    import pandas as pd

    return pd.DataFrame({"adj_close": closes}, index=pd.DatetimeIndex(days))


def test_apply_t_plus_1_fill_reanchors_entry_and_stop():
    from app.modules.strategy.monthly_service import MONTHLY_STOP_LOSS_PCT

    picks = [monthly_strategy_pick({"symbol": "ASELS", "last_price": 100.0}, 1, 1)]
    panel = {"ASELS": _panel_df(["2026-06-01", "2026-06-02", "2026-06-03"], [100.0, 104.0, 90.0])}

    calendar = pd.DatetimeIndex(["2026-06-01", "2026-06-02", "2026-06-03"])
    pending = apply_t_plus_1_fill(picks, panel, datetime(2026, 6, 1), calendar)

    assert pending is False
    # Entry = first close AFTER the snapshot day (104), not the snapshot close (100).
    assert picks[0]["entry_price"] == 104.0
    assert picks[0]["entry_date"] == "2026-06-02"
    assert picks[0]["entry_basis"] == "t_plus_1_close"
    assert picks[0]["stop_price"] == round(104.0 * (1 - MONTHLY_STOP_LOSS_PCT), 2)


def test_apply_t_plus_1_fill_pending_when_no_post_snapshot_bar():
    picks = [monthly_strategy_pick({"symbol": "ASELS", "last_price": 100.0}, 1, 1)]
    panel = {"ASELS": _panel_df(["2026-06-01"], [100.0])}  # fresh month: only snapshot bar

    calendar = pd.DatetimeIndex(["2026-06-01", "2026-06-02"])
    pending = apply_t_plus_1_fill(picks, panel, datetime(2026, 6, 1), calendar)

    assert pending is True
    # Provisional anchor stays on the signal close, flagged as such.
    assert picks[0]["entry_price"] == 100.0
    assert picks[0]["entry_basis"] == "signal_close_pending_fill"
    assert picks[0]["entry_date"] is None


def test_apply_t_plus_1_fill_does_not_use_a_later_symbol_bar():
    picks = [monthly_strategy_pick({"symbol": "ASELS", "last_price": 100.0}, 1, 1)]
    panel = {"ASELS": _panel_df(["2026-06-01", "2026-06-03"], [100.0, 104.0])}
    calendar = pd.DatetimeIndex(["2026-06-01", "2026-06-02", "2026-06-03"])

    pending = apply_t_plus_1_fill(picks, panel, datetime(2026, 6, 1), calendar)

    assert pending is True
    assert picks[0]["entry_date"] is None


# ── dynamic stop evidence ────────────────────────────────────────────────────

def _horizon_run(results):
    # build_stop_evidence only reads .results / .created_at / .execution;
    # a stand-in avoids Beanie's init requirement in DB-less tests.
    from types import SimpleNamespace

    return SimpleNamespace(
        created_at=datetime(2026, 7, 6, 12, 0),
        execution="t_plus_1_close",
        performance_evidence_valid=True,
        results=results,
    )


def test_build_stop_evidence_uses_one_month_pair():
    run = _horizon_run([
        {"horizon_months": 1, "stop_loss": None,
         "metrics": {"final_equity_x": 6.92, "cagr": 0.907, "max_drawdown": -0.238,
                     "sharpe": 2.54, "start": "2023-07-04", "end": "2026-07-02"}},
        {"horizon_months": 1, "stop_loss": 0.10, "ppf_annual": 0.45,
         "metrics": {"final_equity_x": 7.56, "cagr": 0.964, "max_drawdown": -0.192,
                     "sharpe": 3.00, "start": "2023-07-04", "end": "2026-07-02"}},
        {"horizon_months": 3, "stop_loss": None, "metrics": {"final_equity_x": 3.48}},
    ])

    e = build_stop_evidence(run)

    assert e is not None
    assert e["baseline_final_equity_x"] == 6.92
    assert e["stop_cash_final_equity_x"] == 7.56
    assert e["stop_loss_pct"] == 0.10
    assert e["computed_at"] == "2026-07-06"
    assert e["execution"] == "t_plus_1_close"
    assert e["ppf_annual_assumption"] == 0.45
    assert "varsayımı %45.0" in e["note"]
    assert "2023-07-04" in e["note"]


def test_build_stop_evidence_none_without_snapshot_or_pair():
    assert build_stop_evidence(None) is None
    # Snapshot exists but lacks the 1-month stopped variant → no evidence.
    run = _horizon_run([{"horizon_months": 1, "stop_loss": None, "metrics": {}}])
    assert build_stop_evidence(run) is None


def test_build_stop_evidence_rejects_invalid_methodology_evidence():
    run = _horizon_run([
        {"horizon_months": 1, "stop_loss": None, "metrics": {}},
        {"horizon_months": 1, "stop_loss": 0.10, "metrics": {}},
    ])
    run.performance_evidence_valid = False
    assert build_stop_evidence(run) is None
