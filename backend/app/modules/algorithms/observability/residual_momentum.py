"""BIST market-residual momentum proxy.

The Blitz-Huij-Martens paper estimates residuals from a 36-month Fama-French
three-factor regression. BIST does not have point-in-time SMB/HML series in this
project, so production uses an explicitly documented one-factor XU100 proxy:
estimate alpha/beta over ~36 months of daily aligned returns, then rank the most
recent 12-1 months of regression residuals standardized by their volatility.

This is deliberately named/documented as a proxy rather than claiming formula-level
identity with the paper. Price + benchmark; all sectors; cross-sectionally ranked.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import score_high

_BETA_WINDOW = 756       # ~36 months of daily bars
_FORMATION_WINDOW = 273  # ~13 months: 12 months used + one skipped
_SKIP = 21               # skip the most recent ~1 month (12-1)


class ResidualMomentum(Algorithm):
    id = "residual_momentum"
    score_key = "residual_momentum"
    version = "1"
    requires = frozenset({"benchmark"})

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        if ctx.benchmark is None or len(ctx.prices) < _BETA_WINDOW + 1:
            return self._none()
        rs = ctx.prices["adj_close"].pct_change()
        rb = ctx.benchmark["adj_close"].pct_change()
        df = pd.concat([rs, rb], axis=1, join="inner").dropna()
        if len(df) < _BETA_WINDOW:
            return self._none()
        a = df.to_numpy()[-_BETA_WINDOW:]
        y, x = a[:, 0], a[:, 1]
        var = x.var()
        if var <= 0:
            return self._none()
        beta = float(((x - x.mean()) * (y - y.mean())).mean() / var)
        alpha = float(y.mean() - beta * x.mean())
        resid = y - alpha - beta * x
        formation = resid[-_FORMATION_WINDOW:]
        core = formation[:-_SKIP]  # 12-1: drop the most recent month
        sd = core.std()
        if sd <= 0 or len(core) < 100:
            return self._none()
        rm = float(core.sum() / (sd * np.sqrt(len(core))))  # standardized residual momentum
        return AlgorithmResult(
            score=score_high(rm, -2.0, 2.0),
            features={
                "resid_mom_12_1": rm,
                "beta_xu100": beta,
                "alpha_daily": alpha,
                "regression_days": float(_BETA_WINDOW),
            },
            version=self.version,
        )
