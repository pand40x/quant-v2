"""Benchmark-set reporting for the standard monthly strategy backtest.

The goal is to avoid treating BIST100 as the only judge. Each anchor is labeled
by what it actually represents: market price index, selected-stock style
control, FX, or a configurable hurdle assumption.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import pandas as pd

from app.modules.backtest.execution import price_on
from app.modules.backtest.metrics import metrics_from_monthly

Period = tuple[pd.Timestamp, pd.Timestamp]


def _fmt_date(value: Any) -> str:
    return pd.Timestamp(value).strftime("%Y-%m-%d")


def _price_at(df: pd.DataFrame, at: pd.Timestamp) -> float | None:
    return price_on(df, at)


def _periods_from_run(run: Mapping[str, Any]) -> list[Period]:
    rebalances = list(run.get("rebalances") or [])
    exact = [
        (pd.Timestamp(row["enter_date"]), pd.Timestamp(row["exit_date"]))
        for row in rebalances
        if row.get("enter_date") and row.get("exit_date")
    ]
    if len(exact) == len(rebalances):
        return exact

    # Compatibility fallback for hand-built/unit-test payloads. Never infer
    # monthly exits from a DAILY equity curve; an exactly monthly curve remains
    # unambiguous for old fixtures.
    curve = list(run.get("equity_curve") or [])
    if len(curve) == len(rebalances) + 1:
        return [
            (pd.Timestamp(row["date"]), pd.Timestamp(curve[i + 1]["date"]))
            for i, row in enumerate(rebalances)
            if row.get("date") and curve[i + 1].get("date")
        ]
    if len(rebalances) >= 2:
        return [
            (pd.Timestamp(row["date"]), pd.Timestamp(rebalances[i + 1]["date"]))
            for i, row in enumerate(rebalances[:-1])
            if row.get("date") and rebalances[i + 1].get("date")
        ]
    return []


def _series_period_returns(df: pd.DataFrame, periods: Sequence[Period]) -> list[float | None]:
    returns: list[float | None] = []
    for start, end in periods:
        entry = _price_at(df, start)
        exit_ = _price_at(df, end)
        if entry is None or exit_ is None:
            returns.append(None)
            continue
        returns.append(round(exit_ / entry - 1.0, 4))
    return returns


def period_hurdle_returns(periods: Sequence[Period], annual_rate: float) -> list[float]:
    """Convert an annual hurdle into each rebalance window by elapsed days."""
    returns: list[float] = []
    for start, end in periods:
        days = max((end - start).days, 0)
        returns.append((1.0 + annual_rate) ** (days / 365.25) - 1.0)
    return returns


def equal_weight_panel_returns(panel: Mapping[str, pd.DataFrame], periods: Sequence[Period]) -> list[float | None]:
    """Average all available constituent returns in each period."""
    returns: list[float | None] = []
    for start, end in periods:
        period_rets: list[float] = []
        for df in panel.values():
            entry = _price_at(df, start)
            exit_ = _price_at(df, end)
            if entry is None or exit_ is None:
                continue
            period_rets.append(exit_ / entry - 1.0)
        if period_rets:
            returns.append(round(sum(period_rets) / len(period_rets), 4))
        else:
            returns.append(None)
    return returns


def _years(run: Mapping[str, Any], periods: Sequence[Period]) -> float:
    value = run.get("years")
    if isinstance(value, int | float) and value > 0:
        return float(value)
    if periods:
        days = max((periods[-1][1] - periods[0][0]).days, 1)
        return days / 365.25
    return 1.0


def _item(
    *,
    item_id: str,
    label: str,
    kind: str,
    returns: Sequence[float | None],
    years: float,
    strategy_returns: Sequence[float],
    strategy_metrics: Mapping[str, float],
    actual_data: bool,
    note_tr: str,
    annual_assumption: float | None = None,
) -> dict:
    clean_returns = [float(r) for r in returns if r is not None]
    total_periods = len(returns)
    coverage = len(clean_returns) / total_periods if total_periods else 0.0
    comparison_valid = bool(total_periods and len(clean_returns) == total_periods)
    effective_years = years * coverage if coverage else years
    metrics = metrics_from_monthly(clean_returns, effective_years)
    if item_id == "strategy":
        comparison = {
            "beat_months": None,
            "beat_rate": None,
            "excess_total_return": None,
            "excess_cagr": None,
        }
    else:
        pairs = [
            (strategy_ret, benchmark_ret)
            for strategy_ret, benchmark_ret in zip(strategy_returns, returns, strict=False)
            if benchmark_ret is not None
        ]
        beat_months = sum(1 for strategy_ret, benchmark_ret in pairs if strategy_ret > benchmark_ret)
        months = len(pairs)
        comparison = {
            "beat_months": beat_months,
            "beat_rate": round(beat_months / months, 4) if months else None,
            "excess_total_return": (
                round(strategy_metrics["total_return"] - metrics["total_return"], 4)
                if comparison_valid
                else None
            ),
            "excess_cagr": (
                round(strategy_metrics["cagr"] - metrics["cagr"], 4)
                if comparison_valid
                else None
            ),
        }
    out = {
        "id": item_id,
        "label": label,
        "kind": kind,
        "actual_data": actual_data,
        "coverage": round(coverage, 4),
        "comparison_valid": comparison_valid,
        "metrics": metrics,
        "comparison": comparison,
        "monthly_returns": [round(float(r), 4) if r is not None else None for r in returns],
        "note_tr": note_tr,
    }
    if annual_assumption is not None:
        out["annual_assumption"] = round(float(annual_assumption), 4)
    return out


def build_benchmark_set(
    run: Mapping[str, Any],
    *,
    fx: pd.DataFrame | None = None,
    selected_panel: Mapping[str, pd.DataFrame] | None = None,
    cash_annual: float = 0.45,
    inflation_annual: float = 0.50,
) -> dict:
    rebalances = list(run.get("rebalances") or [])
    periods = _periods_from_run(run)
    years = _years(run, periods)
    strategy_returns = [float(row.get("ret", 0.0)) for row in rebalances]
    bist_returns = [float(row.get("benchmark_ret", 0.0)) for row in rebalances]
    strategy_metrics = metrics_from_monthly(strategy_returns, years)

    items = [
        _item(
            item_id="strategy",
            label="Aylık strateji",
            kind="strategy",
            returns=strategy_returns,
            years=years,
            strategy_returns=strategy_returns,
            strategy_metrics=strategy_metrics,
            actual_data=True,
            note_tr="Kaydedilmiş aylık strateji backtest getirileri.",
        ),
        _item(
            item_id="bist100_price",
            label="BIST100 fiyat endeksi",
            kind="market",
            returns=bist_returns,
            years=years,
            strategy_returns=strategy_returns,
            strategy_metrics=strategy_metrics,
            actual_data=True,
            note_tr="XU100 fiyat endeksi; temettü/getiri endeksi değildir.",
        ),
    ]

    if selected_panel:
        items.append(
            _item(
                item_id="selected_pool_equal_weight",
                label="Seçilen havuz eşit ağırlık",
                kind="style",
                returns=equal_weight_panel_returns(selected_panel, periods),
                years=years,
                strategy_returns=strategy_returns,
                strategy_metrics=strategy_metrics,
                actual_data=True,
                note_tr="Stratejinin geçmişte seçtiği hisselerden oluşan fiyat veri kontrolü; işlem maliyeti uygulanmaz.",
            )
        )

    if fx is not None and not fx.empty:
        items.append(
            _item(
                item_id="usdtry",
                label="USD/TRY",
                kind="macro",
                returns=_series_period_returns(fx, periods),
                years=years,
                strategy_returns=strategy_returns,
                strategy_metrics=strategy_metrics,
                actual_data=True,
                note_tr="Aynı aylık pencerede USD/TRY spot değişimi.",
            )
        )

    items.extend(
        [
            _item(
                item_id="cash_hurdle",
                label="Faiz eşiği",
                kind="hurdle",
                returns=period_hurdle_returns(periods, cash_annual),
                years=years,
                strategy_returns=strategy_returns,
                strategy_metrics=strategy_metrics,
                actual_data=False,
                note_tr="Tarihsel mevduat serisi değil; yıllık faiz varsayımından türetilmiş eşik.",
                annual_assumption=cash_annual,
            ),
            _item(
                item_id="inflation_hurdle",
                label="Enflasyon eşiği",
                kind="hurdle",
                returns=period_hurdle_returns(periods, inflation_annual),
                years=years,
                strategy_returns=strategy_returns,
                strategy_metrics=strategy_metrics,
                actual_data=False,
                note_tr="Tarihsel TÜFE serisi değil; yıllık enflasyon varsayımından türetilmiş eşik.",
                annual_assumption=inflation_annual,
            ),
        ]
    )

    monthly = []
    for i, row in enumerate(rebalances):
        monthly.append(
            {
                "date": _fmt_date(row.get("date")),
                "strategy": round(strategy_returns[i], 4),
                "bist100_price": round(bist_returns[i], 4),
            }
        )
        for item in items[2:]:
            if i < len(item["monthly_returns"]):
                monthly[-1][item["id"]] = item["monthly_returns"][i]

    return {
        "strategy_id": run.get("strategy_id"),
        "start": _fmt_date(run.get("start")) if run.get("start") else None,
        "end": _fmt_date(run.get("end")) if run.get("end") else None,
        "years": round(years, 2),
        "periods": len(rebalances),
        "performance_evidence_valid": bool(
            (run.get("methodology") or {}).get("performance_evidence_valid", False)
        ),
        "items": items,
        "monthly": monthly,
        "notes": [
            "BIST100 tek karar kriteri değil; piyasa, stil, makro ve eşik çıpaları birlikte okunur.",
            "Faiz ve enflasyon satırları varsayımdır; repo içinde tarihsel resmi seri yoksa gerçek veri gibi yorumlanmaz.",
        ],
    }
