"""Corporate-action repair (market_data.corporate_actions) + the Data Health
price-discontinuity check. DB-free. See docs/REPORT-PHASE4-engine.md."""
import pandas as pd

from app.modules.data_health.checks import SourceProbe, check_price_discontinuity
from app.modules.data_health.models.report import Status
from app.modules.market_data.corporate_actions import back_adjust, detect_events


def _df(vals):
    idx = pd.date_range("2024-01-01", periods=len(vals), freq="B")
    return pd.DataFrame(
        {"open": vals, "high": vals, "low": vals, "close": vals,
         "adj_close": vals, "volume": [1.0] * len(vals)},
        index=idx,
    )


def test_detects_and_backadjusts_persistent_split():
    # ~800 for 5 days, then a ~10.8x bonus → ~75 that persists.
    df = _df([800, 810, 805, 815, 820, 75, 76, 74, 77, 78])
    adj, events = back_adjust(df)
    assert len(events) == 1
    assert adj["adj_close"].iloc[5] == 75.0                       # post-event bars unchanged
    cross = adj["adj_close"].iloc[5] / adj["adj_close"].iloc[4]   # continuous across the event
    assert 0.5 < cross < 2.0
    # pre-event internal ratios preserved (uniform scaling)
    assert abs(adj["adj_close"].iloc[4] / adj["adj_close"].iloc[3] - 820 / 815) < 1e-9


def test_backadjust_scales_volume_inversely_to_price():
    # Audit fix: volume must scale *inversely* to price across a split/bonus (older bars
    # rebased onto the new, larger share count) so ADV/RVOL stay on one consistent base.
    df = _df([800, 810, 805, 815, 820, 75, 76, 74, 77, 78])
    df["volume"] = [100.0] * len(df)
    adj, events = back_adjust(df)
    assert len(events) == 1
    ratio = events[0]["ratio"]                       # ≈ 75/820 (price drop) < 1
    # prices scale DOWN by the factor, volume scales UP by the same factor (divide)
    assert abs(adj["close"].iloc[4] - 820.0 * ratio) < 1e-9
    assert abs(adj["volume"].iloc[4] - 100.0 / ratio) < 1e-9
    assert adj["volume"].iloc[5] == 100.0            # post-event bar unchanged
    # idempotent: re-running an already-adjusted series leaves volume untouched
    adj2, events2 = back_adjust(adj)
    assert events2 == []
    assert adj2["volume"].tolist() == adj["volume"].tolist()


def test_idempotent_on_continuous_series():
    vals = [100, 101, 102, 101, 103, 104]
    adj, events = back_adjust(_df(vals))
    assert events == []
    assert adj["adj_close"].tolist() == vals


def test_ignores_transient_bad_tick():
    # one-bar spike up then immediate revert → NOT a corporate action (both guards reject)
    assert detect_events(_df([100, 100, 100, 500, 100, 100, 100, 100])["adj_close"]) == []


def test_discontinuity_check_green_when_clean():
    p = SourceProbe(source_id="prices", exists=True, count=10, extra={"discontinuities": 0})
    assert check_price_discontinuity(p).status is Status.GREEN


def test_discontinuity_check_flags_remaining_artifacts():
    p = SourceProbe(source_id="prices", exists=True, count=10, extra={"discontinuities": 16})
    assert check_price_discontinuity(p).status is Status.RED
