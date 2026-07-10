"""Bank Quality — regulatory health for banks (CAR/NPL/ROE/NIM/cost-income) from TBB.
Only the Banka sector. Observability for now; promote to scoring/veto only via OOS backtest.
Ratios are fractions (e.g. CAR 0.16, NPL 0.035)."""
from __future__ import annotations

import math

from app.domain.types import AlgorithmResult
from app.modules.algorithms.base import Algorithm, SymbolContext
from app.modules.algorithms.indicators import score_high, score_low


class BankQuality(Algorithm):
    id = "bank_quality"
    score_key = "bank_quality"
    version = "1"

    def compute(self, ctx: SymbolContext) -> AlgorithmResult:
        if ctx.sector != "Banka" or not ctx.bank_ratios:
            return self._none()
        r = ctx.bank_ratios
        car, npl, roe, nim, ci, roa = (
            r.get("car_ratio"), r.get("npl_ratio"), r.get("roe"), r.get("nim"),
            r.get("cost_to_income"), r.get("roa"),
        )
        raw = (car, npl, roe, roa, nim, ci)
        valid = [value is not None and math.isfinite(float(value)) for value in raw]
        if not all(valid):
            return self._none({"bank_quality_evaluated": float(sum(valid))})
        parts, feats = [], {}
        if car is not None:
            parts.append(score_high(car, 0.12, 0.20))
            feats["car_ratio"] = float(car)
        if npl is not None:
            parts.append(score_low(npl, 0.02, 0.10))
            feats["npl_ratio"] = float(npl)
        if roe is not None:
            parts.append(score_high(roe, 0.10, 0.45))
            feats["roe"] = float(roe)
        if roa is not None:
            parts.append(score_high(roa, 0.0, 0.04))
            feats["roa"] = float(roa)
        if nim is not None:
            parts.append(score_high(nim, 0.02, 0.07))
            feats["nim"] = float(nim)
        if ci is not None:
            parts.append(score_low(ci, 0.30, 0.70))
            feats["cost_to_income"] = float(ci)
        return AlgorithmResult(score=float(sum(parts) / len(parts)), features=feats, version=self.version)
