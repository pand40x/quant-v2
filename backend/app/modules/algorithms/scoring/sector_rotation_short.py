"""Sector Rotation Short — 5-day money-flow rotation: catch the sector money is
flowing into, then the leader inside it. Deliberately saturating (each leg [25,75]),
do not "fix" the saturation."""
from __future__ import annotations

import pandas as pd

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import pct_return, score_high


class SectorRotationShort(Algorithm):
    id = "sector_rotation_short"
    score_key = "sector_rotation_short"
    version = "1"
    requires = frozenset({"benchmark", "sector_index"})

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        df = ctx.prices
        if len(df) < 15 or ctx.benchmark is None or ctx.sector_index is None:
            return self._none()
        if len(ctx.sector_index) < 6 or len(ctx.benchmark) < 6:
            return self._none()

        aligned = pd.concat(
            {
                "stock": df["adj_close"],
                "sector": ctx.sector_index["adj_close"],
                "benchmark": ctx.benchmark["adj_close"],
            },
            axis=1,
            join="inner",
        ).dropna()
        if len(aligned) < 6:
            return self._none()
        stock_5d = pct_return(aligned["stock"], 5)
        sector_5d = pct_return(aligned["sector"], 5)
        bench_5d = pct_return(aligned["benchmark"], 5)
        sector_excess = sector_5d - bench_5d  # sector beating the index
        stock_excess = stock_5d - sector_5d  # stock leading its sector

        feats = {
            "sector_5d_excess": float(sector_excess),
            "stock_5d_excess": float(stock_excess),
        }
        if not (sector_excess > 0 and stock_excess > 0):
            return self._none(feats)

        # Each leg saturates into [25,75]; sum-minus-50 -> [0,100].
        leg_sector = 25 + 0.5 * score_high(sector_excess, 0.0, 0.04)
        leg_stock = 25 + 0.5 * score_high(stock_excess, 0.0, 0.04)
        score = float(min(100.0, max(0.0, leg_sector + leg_stock - 50)))
        return AlgorithmResult(score=score, features=feats, version=self.version)
