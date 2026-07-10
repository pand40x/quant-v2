"""Relative Breakout vs Index — stock/XU100 ratio breaking to a new ~40d relative high
while the stock is also rising in absolute terms."""
from __future__ import annotations

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import pct_return, score_high


class RelativeBreakoutVsIndex(Algorithm):
    id = "relative_breakout_vs_index"
    score_key = "relative_breakout_vs_index"
    version = "1"
    requires = frozenset({"benchmark"})

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        df = ctx.prices
        if len(df) < 60 or ctx.benchmark is None:
            return self._none()
        bench = ctx.benchmark["adj_close"].reindex(df.index).ffill()
        ratio = (df["adj_close"] / bench).dropna()
        if len(ratio) < 41:
            return self._none()
        cur = ratio.iloc[-1]
        # Compare today's ratio with the PRIOR 40 sessions. Including today in
        # the maximum makes proximity <= 1 and renders the 1.03 breakout target
        # mathematically unreachable.
        rel_high_40 = ratio.iloc[-41:-1].max()
        proximity = cur / rel_high_40 if rel_high_40 else 0.0
        rel_accel = cur / ratio.iloc[-20] if ratio.iloc[-20] else 0.0
        stock_n_ret = pct_return(df["adj_close"], 40)

        feats = {
            "rel_proximity": float(proximity), "rel_accel": float(rel_accel),
            "stock_40d_ret": float(stock_n_ret),
        }
        if not (proximity >= 0.97 and stock_n_ret > 0):
            return self._none(feats)
        score = (
            score_high(proximity, 0.95, 1.03) * 0.5
            + score_high(rel_accel, 0.97, 1.10) * 0.3
            + score_high(stock_n_ret, 0.0, 0.3) * 0.2
        )
        return AlgorithmResult(score=float(score), features=feats, version=self.version)
