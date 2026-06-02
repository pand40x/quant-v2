"""value_composite (H1): E/P + B/P value factor + its cross-sectional ranking in
the pipeline. DB-free. See docs/BRIEFING-QUANT-METHODS.md (H1)."""
import numpy as np
import pandas as pd

from app.modules.algorithms.base import SymbolContext
from app.modules.algorithms.observability.value_composite import ValueComposite
from app.modules.pipeline.runner import run_strategy
from app.modules.strategy.builtin import MOMENTUM_BREAKOUT


def _flat_px(price=100.0, n=320):
    idx = pd.date_range("2022-01-01", periods=n, freq="B")
    return pd.DataFrame(
        {"open": price, "high": price, "low": price, "close": price,
         "adj_close": price, "volume": 1.0e6},
        index=idx,
    )


def _ctx(sector="Sanayi", funds=None, price=100.0):
    px = _flat_px(price)
    return SymbolContext(symbol="X", prices=px, at=px.index[-1], sector=sector, fundamentals=funds)


def test_value_none_for_banks():
    f = {"cur": {"net_income": 10, "total_assets": 100, "total_liabilities": 40, "shares": 1}}
    assert ValueComposite().compute(_ctx("Banka", f)).score is None


def test_value_none_without_fundamentals():
    assert ValueComposite().compute(_ctx("Sanayi", None)).score is None


def test_value_emits_ep_and_bp_features():
    # price 100, shares 1 → mcap 100; ni 20 → E/P 0.2; equity 60 → B/P 0.6
    f = {"cur": {"net_income": 20, "total_assets": 100, "total_liabilities": 40, "shares": 1}}
    res = ValueComposite().compute(_ctx("Sanayi", f, price=100.0))
    assert res.score is not None
    assert abs(res.features["val_ep"] - 0.2) < 1e-9
    assert abs(res.features["val_bp"] - 0.6) < 1e-9


def test_pipeline_cross_sectional_value_rank():
    """Cheaper (higher E/P) → higher value percentile, across the cross-section."""
    idx = pd.date_range("2022-01-01", periods=400, freq="B")
    rng = np.random.default_rng(7)
    close = 100 * np.cumprod(1 + rng.normal(0.001, 0.01, 400))
    px = pd.DataFrame(
        {"open": close, "high": close * 1.01, "low": close * 0.99, "close": close,
         "adj_close": close, "volume": rng.uniform(1e6, 5e6, 400)},
        index=idx,
    )
    bench = px.copy()
    at = idx[-1]
    # identical prices → identical market cap → E/P ordered purely by net_income.
    ctxs = [
        SymbolContext(symbol=s, prices=px, at=at, sector="Sanayi", benchmark=bench,
                      fundamentals={"cur": {"net_income": ni, "shares": 1.0}})
        for s, ni in [("AAA", 1.0), ("BBB", 50.0), ("CCC", 200.0)]
    ]
    out = run_strategy(ctxs, MOMENTUM_BREAKOUT)
    vals = {s.symbol: s.scores.get("value_composite") for s in out}
    assert vals == {"AAA": 0.0, "BBB": 50.0, "CCC": 100.0}
