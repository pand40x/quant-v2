"""Momentum Acceleration — the derivative of momentum: is the stock waking up?"""
from __future__ import annotations

import numpy as np

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import pct_return, score_high


class MomentumAcceleration(Algorithm):
    id = "momentum_acceleration"
    score_key = "mom_acc"
    version = "1"

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        close = ctx.prices["adj_close"]
        if len(close) < 95:
            return self._none()
        ret20 = pct_return(close, 20)
        ret90 = pct_return(close, 90)
        feats = {"ret20d": float(ret20), "ret90d": float(ret90)}
        if not (ret20 > 0):
            return self._none(feats)
        # Compare geometric daily rates; dividing cumulative returns by days is
        # only a linear approximation and biases high-volatility paths.
        daily20 = float(np.expm1(np.log1p(ret20) / 20.0))
        daily90 = float(np.expm1(np.log1p(ret90) / 90.0))
        accel = daily20 - daily90
        feats["accel"] = float(accel)
        score = score_high(accel, -0.001, 0.004)
        return AlgorithmResult(score=float(score), features=feats, version=self.version)
