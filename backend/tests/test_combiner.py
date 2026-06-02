"""The heart of the system: missing_as_zero keeps missing weights in the denominator."""
from app.modules.strategy.combiners import combine_missing_as_zero

WEIGHTS = {"a": 0.5, "b": 0.3, "c": 0.2}


def test_full_coverage_is_weighted_average():
    scores = {"a": 100.0, "b": 100.0, "c": 100.0}
    assert combine_missing_as_zero(scores, WEIGHTS) == 100.0


def test_missing_factor_counts_as_zero_not_dropped():
    # only "a" present (weight 0.5). Denominator stays 1.0, so 100*0.5/1.0 = 50.
    scores = {"a": 100.0}
    assert combine_missing_as_zero(scores, WEIGHTS) == 50.0


def test_multi_factor_confirmed_beats_single_factor():
    single = combine_missing_as_zero({"a": 90.0}, WEIGHTS)
    multi = combine_missing_as_zero({"a": 70.0, "b": 70.0, "c": 70.0}, WEIGHTS)
    assert multi > single  # 70 > 45 — confirmation wins over one strong factor


def test_empty_weights_returns_none():
    assert combine_missing_as_zero({}, {}) is None
