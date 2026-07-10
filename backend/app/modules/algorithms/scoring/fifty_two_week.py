"""52-Week Strength (George-Hwang) — stuck to the 52-week high with volume confirmation."""
from __future__ import annotations

import math

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import ema, pct_return, relative_strength, score_high


class FiftyTwoWeek(Algorithm):
    id = "fifty_two_week"
    score_key = "fifty_two_week"
    version = "1"
    requires = frozenset({"benchmark"})

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        df = ctx.prices
        if len(df) < 260 or ctx.benchmark is None or len(ctx.benchmark) < 61:
            return self._none()
        close = df["adj_close"]
        c = close.iloc[-1]
        # yfinance High is RAW (auto_adjust=False) while close is adj_close, so a raw
        # 52w high is inflated for any stock with a split/dividend → proximity is biased
        # low and the >=90 gate never fired. Put High on the adjusted basis first.
        adj_factor = (df["adj_close"] / df["close"]).replace([float("inf"), float("-inf")], 1.0).fillna(1.0)
        high_52w = float((df["high"] * adj_factor).tail(252).max())
        proximity = c / high_52w * 100 if high_52w else 0.0
        ema20 = ema(close, 20)
        ema50 = ema(close, 50)
        ema20_slope = (ema20.iloc[-1] - ema20.iloc[-4]) / ema20.iloc[-4] if ema20.iloc[-4] else 0
        ret20 = pct_return(close, 20)
        rvol_5d = float(df["volume"].tail(5).mean() / df["volume"].tail(60).mean()) if df["volume"].tail(60).mean() else 0.0
        rs60 = relative_strength(close, ctx.benchmark["adj_close"], 60)

        feats = {
            "proximity_52w": float(proximity), "rvol_5d": float(rvol_5d),
            "rs60": float(rs60), "ret20d": float(ret20),
        }
        # NB: a 5d/60d volume SURGE is structurally incompatible with sitting at the 52w
        # high (post-runup volume dries up → rvol ~0.3 for these names), so requiring it as
        # a hard gate zeroed the factor entirely. rvol stays as a soft score term below;
        # it is no longer a disqualifier.
        gates = [
            proximity >= 90,
            ema20_slope > 0,
            ret20 > 0,
            c > ema50.iloc[-1],
            math.isfinite(rs60),
        ]
        if not all(gates):
            return self._none(feats)

        ema_quality = score_high(ema20.iloc[-1] / ema50.iloc[-1], 1.0, 1.1)
        score = (
            score_high(proximity, 80, 100) * 0.45
            + score_high(rs60, 0.6, 2.5) * 0.25
            + score_high(rvol_5d, 0.8, 4) * 0.15
            + ema_quality * 0.15
        )
        return AlgorithmResult(score=float(score), features=feats, version=self.version)
