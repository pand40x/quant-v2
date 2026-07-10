"""Trend Leaders — established uptrend leaders (EMA structure + relative strength + ADX)."""
from __future__ import annotations

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import (
    adjusted_ohlc,
    adx,
    atr,
    ema,
    pct_return,
    relative_strength,
    score_high,
    score_low,
)


class TrendLeaders(Algorithm):
    id = "trend_leaders"
    score_key = "trend_leaders"
    version = "1"
    requires = frozenset({"benchmark"})

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        df = ctx.prices
        if len(df) < 220 or ctx.benchmark is None or len(ctx.benchmark) < 220:
            return self._none()
        close = df["adj_close"]
        ema50 = ema(close, 50)
        ema200 = ema(close, 200)
        c = close.iloc[-1]
        ema50_slope = (ema50.iloc[-1] - ema50.iloc[-6]) / ema50.iloc[-6] if ema50.iloc[-6] else 0
        rs60 = relative_strength(close, ctx.benchmark["adj_close"], 60)
        ret20 = pct_return(close, 20)
        adv20 = float((df["close"] * df["volume"]).tail(20).mean())
        indicator_df = adjusted_ohlc(df)
        atr_pct = atr(indicator_df) / c * 100 if c else float("nan")
        adx14 = adx(indicator_df)

        feats = {
            "rs60": float(rs60), "ret20d": float(ret20), "adx14": float(adx14),
            "atr_pct": float(atr_pct), "ema50_slope": float(ema50_slope),
            "avg_volume_tl": float(adv20),
        }
        # NaN comparisons evaluate False, so missing data naturally fails a gate.
        # atr_pct is gated too (self-compare is False only for NaN) — otherwise a NaN
        # ATR would leak through the score sum and return NaN instead of None.
        gates = [
            c > ema50.iloc[-1],
            c > ema200.iloc[-1],
            ema50_slope > 0.005,
            rs60 > 1.03,
            ret20 > 0,
            adv20 >= 50_000_000,
            atr_pct == atr_pct,
            adx14 == adx14,
        ]
        if not all(gates):
            return self._none(feats)

        ema_struct = score_high(ema50.iloc[-1] / ema200.iloc[-1], 1.0, 1.15)
        score = (
            score_high(rs60, 0.6, 2.5) * 0.35
            + score_high(ret20 * 100, 0, 15) * 0.20
            + ema_struct * 0.25
            + score_high(adx14, 15, 45) * 0.10
            + score_low(atr_pct, 0.8, 3.0) * 0.10
        )
        return AlgorithmResult(score=float(score), features=feats, version=self.version)
