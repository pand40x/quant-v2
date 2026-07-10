import pytest

from app.core.config import settings
from app.domain.enums import Label
from app.domain.labels import score_to_label
from app.modules.strategy.builtin import MOMENTUM_BREAKOUT
from app.modules.strategy.risk_adjustments import apply_atr_score_penalty, inverse_vol_weights


def test_label_thresholds():
    assert score_to_label(50.0) == Label.STRONG_BUY
    assert score_to_label(49.99) == Label.BUY
    assert score_to_label(40.0) == Label.BUY
    assert score_to_label(39.9) == Label.HOLD
    assert score_to_label(30.0) == Label.HOLD
    assert score_to_label(29.9) == Label.AVOID
    assert score_to_label(None) == Label.AVOID


def test_production_weight_contract_covers_all_six_factors():
    assert list(MOMENTUM_BREAKOUT.weights) == MOMENTUM_BREAKOUT.scoring_algos
    assert sum(MOMENTUM_BREAKOUT.weights.values()) == pytest.approx(1.03)


def test_veto_caps_sit_below_strong_buy():
    # A vetoed pick must drop OUT of STRONG_BUY (>=50) into BUY, never stay STRONG_BUY.
    assert settings.veto_high_vol_cap < settings.label_strong_buy
    assert settings.veto_bear_cap < settings.label_strong_buy
    assert settings.veto_panic_cap < settings.label_strong_buy
    assert score_to_label(settings.veto_high_vol_cap) == Label.BUY
    assert score_to_label(settings.veto_panic_cap) == Label.BUY


def test_production_atr_soft_penalty_defaults():
    assert settings.backtest_top_n == 12
    assert settings.backtest_sector_cap == 2
    assert settings.recommendation_top_n == 12
    assert settings.atr_score_penalty_above == 5.5
    assert settings.atr_score_penalty_per_pct == 6.0

    assert apply_atr_score_penalty(70.0, 5.5) == 70.0
    assert apply_atr_score_penalty(70.0, 6.0) == 67.0
    assert apply_atr_score_penalty(5.0, 7.0) == 0.0
    assert apply_atr_score_penalty(70.0, float("nan")) == 70.0
    assert apply_atr_score_penalty(70.0, float("inf")) == 70.0


def test_inverse_vol_treats_nonfinite_values_as_missing():
    weights = inverse_vol_weights([0.02, float("inf"), float("nan")])
    assert weights == pytest.approx([1 / 3, 1 / 3, 1 / 3])
