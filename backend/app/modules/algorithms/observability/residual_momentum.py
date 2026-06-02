"""Residual / idiosyncratic momentum (Blitz-Huij-Martens; Daniel-Moskowitz crash
mitigation): 12-1 momentum of returns orthogonalized to the market (XU100),
standardized by residual volatility. ~Half the volatility of plain momentum with a
similar premium and far fewer crashes. Price + benchmark; all sectors; observability.
Tested for scoring adoption (briefing H6). Emits a standardized raw signal; the OOS
experiment ranks it cross-sectionally.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import score_high

_WINDOW = 273   # ~13 months of daily bars
_SKIP = 21      # skip the most recent ~1 month (12-1)


class ResidualMomentum(Algorithm):
    id = "residual_momentum"
    score_key = "residual_momentum"
    version = "1"
    requires = frozenset({"benchmark"})

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        if ctx.benchmark is None or len(ctx.prices) < _WINDOW + 1:
            return self._none()
        rs = ctx.prices["adj_close"].pct_change()
        rb = ctx.benchmark["adj_close"].pct_change()
        df = pd.concat([rs, rb], axis=1, join="inner").dropna()
        if len(df) < _WINDOW:
            return self._none()
        a = df.to_numpy()[-_WINDOW:]
        y, x = a[:, 0], a[:, 1]
        var = x.var()
        if var <= 0:
            return self._none()
        beta = float(((x - x.mean()) * (y - y.mean())).mean() / var)
        resid = y - beta * x
        core = resid[:-_SKIP]  # 12-1: drop the most recent month
        sd = core.std()
        if sd <= 0 or len(core) < 100:
            return self._none()
        rm = float(core.sum() / (sd * np.sqrt(len(core))))  # standardized residual momentum
        return AlgorithmResult(
            score=score_high(rm, -2.0, 2.0),
            features={"resid_mom_12_1": rm, "beta_xu100": beta},
            version=self.version,
        )
