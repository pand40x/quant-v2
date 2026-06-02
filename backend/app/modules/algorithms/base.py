"""Algorithm contract + per-symbol evaluation context.

An Algorithm is stateless: compute(ctx) -> AlgorithmResult. score is 0-100 or None.
Everything an algorithm may read lives on the context, already sliced to <= at.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from app.domain.types import AlgorithmResult


@dataclass(slots=True)
class SymbolContext:
    symbol: str
    prices: pd.DataFrame  # the stock, ts-indexed, sliced to <= at
    at: pd.Timestamp
    sector: str | None = None
    benchmark: pd.DataFrame | None = None  # XU100
    sector_index: pd.DataFrame | None = None  # SYNTH_<sector>
    fx: pd.DataFrame | None = None  # USDTRY
    fundamentals: dict | None = None  # {'cur': {...}, 'prev': {...}} | None
    analyst: dict | None = None  # {'target_mean','n_analysts','rec_key','last_price'} | None
    foreign: dict | None = None  # {'foreign_ratio','chg_1w','chg_1m'} | None (İş Yatırım)
    dilution: dict | None = None  # {'months_since_rights','rights_ratio'} | None
    bank_ratios: dict | None = None  # {'car_ratio','npl_ratio','roe','nim','cost_to_income'} | None


class Algorithm:
    id: str = "base"
    score_key: str = "base"
    version: str = "1"
    requires: frozenset[str] = frozenset()  # 'benchmark' | 'sector_index' | 'fx'

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:  # pragma: no cover
        raise NotImplementedError

    @staticmethod
    def _none(features: dict | None = None) -> AlgorithmResult:
        return AlgorithmResult(score=None, features=features or {})
