from app.core.config import settings
from app.domain.enums import Label
from app.domain.labels import score_to_label


def test_label_thresholds():
    assert score_to_label(50.0) == Label.STRONG_BUY
    assert score_to_label(49.99) == Label.BUY
    assert score_to_label(40.0) == Label.BUY
    assert score_to_label(39.9) == Label.HOLD
    assert score_to_label(30.0) == Label.HOLD
    assert score_to_label(29.9) == Label.AVOID
    assert score_to_label(None) == Label.AVOID


def test_veto_caps_sit_below_strong_buy():
    # A vetoed pick must drop OUT of STRONG_BUY (>=50) into BUY, never stay STRONG_BUY.
    assert settings.veto_high_vol_cap < settings.label_strong_buy
    assert settings.veto_bear_cap < settings.label_strong_buy
    assert settings.veto_panic_cap < settings.label_strong_buy
    assert score_to_label(settings.veto_high_vol_cap) == Label.BUY
    assert score_to_label(settings.veto_panic_cap) == Label.BUY
