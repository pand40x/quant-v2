from __future__ import annotations

from datetime import datetime

from app.domain.types import ScoredSymbol
from app.modules.signals.repository import _to_doc, year_months


def test_to_doc_drops_none_and_nan_features():
    """Historical backfill can produce None features (insufficient early history);
    they must be dropped like NaN, not crash on float(None)."""
    ss = ScoredSymbol(
        symbol="AAA",
        sector="Sanayi",
        scores={"momentum_12_1": 80.0},
        features={"atr_pct": 0.05, "missing": None, "nan_feat": float("nan")},
        combined_score=80.0,
        label="STRONG_BUY",
    )

    doc = _to_doc(ss, datetime(2024, 1, 2), "momentum_breakout", "live")

    assert doc["features"] == {"atr_pct": 0.05}
    assert doc["symbol"] == "AAA"
    assert doc["combined_score"] == 80.0
    assert doc["mode"] == "live"


def test_year_months_dedupes_and_sorts():
    dates = [datetime(2026, 5, 4), datetime(2026, 4, 1), datetime(2026, 5, 29), "2026-03-31"]

    assert year_months(dates) == ["2026-03", "2026-04", "2026-05"]
    assert year_months([]) == []
