from __future__ import annotations

from datetime import datetime

import pytest
from fastapi import HTTPException

from app.api.routes import _month_bounds, _monthly_strategy_pick, _no_store_json, _same_day


def test_month_bounds_accepts_year_month():
    start, end = _month_bounds("2026-06", datetime(2026, 5, 29))

    assert start.strftime("%Y-%m-%d") == "2026-06-01"
    assert end.strftime("%Y-%m-%d") == "2026-07-01"


def test_month_bounds_defaults_to_latest_month():
    start, end = _month_bounds(None, datetime(2026, 6, 3))

    assert start.strftime("%Y-%m-%d") == "2026-06-01"
    assert end.strftime("%Y-%m-%d") == "2026-07-01"


def test_month_bounds_rejects_invalid_month():
    with pytest.raises(HTTPException):
        _month_bounds("2026-13", datetime(2026, 6, 3))


def test_same_day_ignores_intraday_time():
    assert _same_day(datetime(2026, 6, 3, 10, 30), datetime(2026, 6, 3, 18, 10))
    assert not _same_day(datetime(2026, 6, 3), datetime(2026, 6, 4))


def test_monthly_strategy_pick_uses_precise_equal_weight_and_stop():
    pick = _monthly_strategy_pick({"symbol": "ASELS", "last_price": 100.0}, rank=1, n_picks=12)

    assert pick["rank"] == 1
    assert pick["target_weight"] == pytest.approx(1 / 12, rel=0, abs=0.000001)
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
    from app.api.routes import _MONTHLY_STOP_LOSS_PCT, _apply_t_plus_1_fill

    picks = [_monthly_strategy_pick({"symbol": "ASELS", "last_price": 100.0}, 1, 1)]
    panel = {"ASELS": _panel_df(["2026-06-01", "2026-06-02", "2026-06-03"], [100.0, 104.0, 90.0])}

    pending = _apply_t_plus_1_fill(picks, panel, datetime(2026, 6, 1))

    assert pending is False
    # Entry = first close AFTER the snapshot day (104), not the snapshot close (100).
    assert picks[0]["entry_price"] == 104.0
    assert picks[0]["entry_date"] == "2026-06-02"
    assert picks[0]["entry_basis"] == "t_plus_1_close"
    assert picks[0]["stop_price"] == round(104.0 * (1 - _MONTHLY_STOP_LOSS_PCT), 2)


def test_apply_t_plus_1_fill_pending_when_no_post_snapshot_bar():
    from app.api.routes import _apply_t_plus_1_fill

    picks = [_monthly_strategy_pick({"symbol": "ASELS", "last_price": 100.0}, 1, 1)]
    panel = {"ASELS": _panel_df(["2026-06-01"], [100.0])}  # fresh month: only snapshot bar

    pending = _apply_t_plus_1_fill(picks, panel, datetime(2026, 6, 1))

    assert pending is True
    # Provisional anchor stays on the signal close, flagged as such.
    assert picks[0]["entry_price"] == 100.0
    assert picks[0]["entry_basis"] == "signal_close_pending_fill"
    assert picks[0]["entry_date"] is None
