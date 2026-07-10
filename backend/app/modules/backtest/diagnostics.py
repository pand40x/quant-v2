"""Backtest diagnostics: period, benchmark, and regime summaries.

Pure helpers live here so the API, CLI, and tests can share the same logic
without touching MongoDB or the production signal engine.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime

import pandas as pd

from app.domain.enums import Regime
from app.modules.algorithms.indicators import atr
from app.modules.algorithms.regime import classify_regime

DEFAULT_REGIME_CANDIDATES = ("trend_strength", "stress_drawdown")


def _round4(value: float) -> float:
    return round(float(value), 4)


def _date_str(value: object) -> str:
    if isinstance(value, datetime):
        return pd.Timestamp(value).strftime("%Y-%m-%d")
    return pd.Timestamp(str(value)).strftime("%Y-%m-%d")


def _regime_value(value: object) -> str:
    if isinstance(value, Regime):
        return value.value
    if value is None:
        return Regime.UNKNOWN.value
    return str(value)


def compound_returns(returns: Iterable[float]) -> float:
    equity = 1.0
    for ret in returns:
        equity *= 1.0 + float(ret)
    return _round4(equity - 1.0)


def rebalance_verdict(ret: float, benchmark_ret: float) -> str:
    """Frontend-compatible monthly verdict id."""
    excess = _round4(float(ret) - float(benchmark_ret))
    if excess <= -0.08 or ret <= -0.10:
        return "disaster"
    if excess <= -0.02 or (ret < 0 and benchmark_ret > 0):
        return "bad"
    if excess >= 0.08 and ret > 0:
        return "excellent"
    if excess >= 0.02:
        return "good"
    return "neutral"


def rebalance_diagnostic_fields(ret: float, benchmark_ret: float, regime: object) -> dict:
    excess = _round4(float(ret) - float(benchmark_ret))
    return {
        "regime": _regime_value(regime),
        "excess": excess,
        "beat_benchmark": excess > 0,
        "verdict": rebalance_verdict(float(ret), float(benchmark_ret)),
    }


def _monthly_rows(rebalances: Sequence[Mapping]) -> list[dict]:
    rows: list[dict] = []
    for rb in rebalances:
        ret = float(rb.get("ret", 0.0) or 0.0)
        bench = float(rb.get("benchmark_ret", 0.0) or 0.0)
        excess = ret - bench
        date = _date_str(rb.get("date"))
        rows.append(
            {
                "date": date,
                "month": date[:7],
                "year": int(date[:4]),
                "strategy_ret": _round4(ret),
                "benchmark_ret": _round4(bench),
                "excess": _round4(excess),
                "beat_benchmark": bool(rb.get("beat_benchmark", excess > 0)),
                "verdict": str(rb.get("verdict") or rebalance_verdict(ret, bench)),
                "regime": _regime_value(rb.get("regime")),
                "picks": list(rb.get("picks") or []),
            }
        )
    return rows


def _summarize_period(rows: Sequence[dict]) -> dict:
    months = len(rows)
    beat = sum(1 for row in rows if row["beat_benchmark"])
    strat = compound_returns(row["strategy_ret"] for row in rows)
    bench = compound_returns(row["benchmark_ret"] for row in rows)
    excesses = [row["excess"] for row in rows]
    verdicts = Counter(row["verdict"] for row in rows)
    return {
        "months": months,
        "beat_months": beat,
        "beat_rate": _round4(beat / months) if months else 0.0,
        "strategy_total_return": strat,
        "benchmark_total_return": bench,
        "excess_total_return": _round4(strat - bench),
        "avg_excess": _round4(sum(excesses) / months) if months else 0.0,
        "worst_excess": _round4(min(excesses)) if excesses else 0.0,
        "best_excess": _round4(max(excesses)) if excesses else 0.0,
        "verdicts": dict(sorted(verdicts.items())),
    }


def _yearly_summary(rows: Sequence[dict]) -> list[dict]:
    grouped: dict[int, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[int(row["year"])].append(row)

    out: list[dict] = []
    for year in sorted(grouped):
        items = grouped[year]
        strat = compound_returns(row["strategy_ret"] for row in items)
        bench = compound_returns(row["benchmark_ret"] for row in items)
        beat = sum(1 for row in items if row["beat_benchmark"])
        out.append(
            {
                "year": year,
                "months": len(items),
                "beat_months": beat,
                "beat_rate": _round4(beat / len(items)),
                "strategy_return": strat,
                "benchmark_return": bench,
                "excess_return": _round4(strat - bench),
                "avg_excess": _round4(sum(row["excess"] for row in items) / len(items)),
            }
        )
    return out


def _capture(rows: Sequence[dict], positive_benchmark: bool) -> float | None:
    items = [
        row for row in rows
        if (row["benchmark_ret"] > 0 if positive_benchmark else row["benchmark_ret"] < 0)
    ]
    if not items:
        return None
    avg_bench = sum(row["benchmark_ret"] for row in items) / len(items)
    if avg_bench == 0:
        return None
    avg_strategy = sum(row["strategy_ret"] for row in items) / len(items)
    return _round4(avg_strategy / avg_bench)


def _regime_summary(rows: Sequence[dict]) -> list[dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[_regime_value(row.get("regime"))].append(row)

    out: list[dict] = []
    for regime in sorted(grouped):
        items = grouped[regime]
        beat = sum(1 for row in items if row["beat_benchmark"])
        strat = compound_returns(row["strategy_ret"] for row in items)
        bench = compound_returns(row["benchmark_ret"] for row in items)
        out.append(
            {
                "regime": regime,
                "months": len(items),
                "beat_months": beat,
                "beat_rate": _round4(beat / len(items)),
                "strategy_return": strat,
                "benchmark_return": bench,
                "excess_return": _round4(strat - bench),
                "avg_excess": _round4(sum(row["excess"] for row in items) / len(items)),
                "upside_capture": _capture(items, positive_benchmark=True),
                "downside_capture": _capture(items, positive_benchmark=False),
            }
        )
    return out


def _infer_missing_regimes(
    rows: list[dict],
    benchmark: pd.DataFrame | None,
    fx: pd.DataFrame | None = None,
) -> list[dict]:
    if benchmark is None or benchmark.empty:
        return rows
    out: list[dict] = []
    for row in rows:
        if row.get("regime") != Regime.UNKNOWN.value:
            out.append(row)
            continue
        date = pd.Timestamp(row["date"])
        bench_slice = benchmark[benchmark.index <= date]
        fx_slice = fx[fx.index <= date] if fx is not None else None
        inferred = classify_regime_candidate("baseline", bench_slice, fx_slice).value
        out.append({**row, "regime": inferred})
    return out


def _stress_detected(benchmark: pd.DataFrame, fx: pd.DataFrame | None = None) -> bool:
    if benchmark is None or len(benchmark) < 60:
        return False
    close = benchmark["close"]
    latest = float(close.iloc[-1])
    rolling_peak = float(close.tail(126).max())
    drawdown = latest / rolling_peak - 1.0 if rolling_peak > 0 else 0.0
    atr60 = atr(benchmark.tail(90), period=60)
    atr_ratio = atr60 / latest if latest > 0 else 0.0

    fx_vol = 0.0
    if fx is not None and len(fx) >= 21:
        fx_vol = float(fx["close"].pct_change().tail(20).std())

    return drawdown <= -0.18 or atr_ratio > 0.045 or fx_vol > 0.025


def classify_regime_candidate(
    name: str,
    benchmark: pd.DataFrame | None,
    fx: pd.DataFrame | None = None,
) -> Regime:
    if benchmark is None or len(benchmark) < 200:
        return Regime.UNKNOWN
    if name == "baseline":
        return classify_regime(benchmark, fx)

    close = benchmark["close"]
    latest = float(close.iloc[-1])
    ma200 = float(close.rolling(200).mean().iloc[-1])

    if name == "stress_drawdown":
        if _stress_detected(benchmark, fx):
            return Regime.PANIC
        return Regime.BULL if latest > ma200 else Regime.BEAR

    if name == "trend_strength":
        if _stress_detected(benchmark, fx):
            return Regime.PANIC
        ma50 = close.rolling(50).mean()
        slope50 = float(ma50.iloc[-1] / ma50.iloc[-21] - 1.0) if ma50.iloc[-21] else 0.0
        mom63 = float(close.iloc[-1] / close.iloc[-64] - 1.0) if close.iloc[-64] else 0.0
        if latest > ma200 and (slope50 > 0 or mom63 > 0):
            return Regime.BULL
        if latest < ma200 and (slope50 < 0 or mom63 < 0):
            return Regime.BEAR
        return classify_regime(benchmark, fx)

    raise ValueError(f"unknown regime candidate: {name}")


def _candidate_labels_by_month(
    rows: Sequence[Mapping],
    benchmark: pd.DataFrame | None,
    fx: pd.DataFrame | None,
    candidates: Sequence[str],
) -> dict[str, list[str]]:
    """One look-ahead-safe regime classification per (month, candidate).

    Returns {} when no benchmark is available so the diagnostics payload stays
    candidate-free, mirroring the historical early-return.
    """
    if benchmark is None or benchmark.empty:
        return {}
    labels: dict[str, list[str]] = {candidate: [] for candidate in candidates}
    for row in rows:
        date = pd.Timestamp(row.get("date"))
        bench_slice = benchmark[benchmark.index <= date]
        fx_slice = fx[fx.index <= date] if fx is not None else None
        for candidate in candidates:
            labels[candidate].append(classify_regime_candidate(candidate, bench_slice, fx_slice).value)
    return labels


def _candidate_report_from_labels(
    rows: Sequence[Mapping],
    labels_by_month: Mapping[str, Sequence[str]],
    candidates: Sequence[str],
) -> list[dict]:
    out: list[dict] = []
    for candidate in candidates:
        if candidate not in labels_by_month:
            continue
        labels = list(labels_by_month[candidate])
        usable = 0
        agreements = 0
        for row, label in zip(rows, labels, strict=False):
            baseline = _regime_value(row.get("regime"))
            if baseline != Regime.UNKNOWN.value:
                usable += 1
                agreements += int(label == baseline)
        out.append(
            {
                "candidate": candidate,
                "months": len(labels),
                "agreement_rate": _round4(agreements / usable) if usable else 0.0,
                "distribution": dict(sorted(Counter(labels).items())),
            }
        )
    return out


def _attach_candidate_regimes(
    rows: Sequence[Mapping],
    labels_by_month: Mapping[str, Sequence[str]],
    candidates: Sequence[str],
) -> list[dict]:
    """Embed each month's candidate regime labels so the frontend can window them."""
    out: list[dict] = []
    for i, row in enumerate(rows):
        candidate_regimes = {
            candidate: labels_by_month[candidate][i]
            for candidate in candidates
            if candidate in labels_by_month and i < len(labels_by_month[candidate])
        }
        out.append({**dict(row), "candidate_regimes": candidate_regimes})
    return out


def candidate_regime_report(
    rebalances: Sequence[Mapping],
    benchmark: pd.DataFrame | None,
    fx: pd.DataFrame | None = None,
    candidates: Sequence[str] = DEFAULT_REGIME_CANDIDATES,
) -> list[dict]:
    labels_by_month = _candidate_labels_by_month(rebalances, benchmark, fx, candidates)
    return _candidate_report_from_labels(rebalances, labels_by_month, candidates)


def _candidate_labeled_rows(
    rows: Sequence[Mapping],
    benchmark: pd.DataFrame | None,
    fx: pd.DataFrame | None,
    candidate: str,
) -> list[dict]:
    if benchmark is None or benchmark.empty:
        return []
    out: list[dict] = []
    for row in rows:
        date = pd.Timestamp(row.get("date"))
        bench_slice = benchmark[benchmark.index <= date]
        fx_slice = fx[fx.index <= date] if fx is not None else None
        label = classify_regime_candidate(candidate, bench_slice, fx_slice).value
        out.append({**dict(row), "baseline_regime": _regime_value(row.get("regime")), "regime": label})
    return out


def candidate_regime_tests(
    rows: Sequence[Mapping],
    benchmark: pd.DataFrame | None,
    fx: pd.DataFrame | None = None,
    candidates: Sequence[str] = DEFAULT_REGIME_CANDIDATES,
) -> list[dict]:
    """Performance summaries if each research candidate had labeled the months."""
    if benchmark is None or benchmark.empty:
        return []
    report: list[dict] = []
    for candidate in candidates:
        labeled = _candidate_labeled_rows(rows, benchmark, fx, candidate)
        usable = [row for row in labeled if row["baseline_regime"] != Regime.UNKNOWN.value]
        agreements = sum(1 for row in usable if row["baseline_regime"] == row["regime"])
        divergences = [
            {
                "date": row["date"],
                "baseline_regime": row["baseline_regime"],
                "candidate_regime": row["regime"],
                "strategy_ret": row["strategy_ret"],
                "benchmark_ret": row["benchmark_ret"],
                "excess": row["excess"],
                "verdict": row["verdict"],
                "picks": row.get("picks", []),
            }
            for row in labeled
            if row["baseline_regime"] != Regime.UNKNOWN.value and row["baseline_regime"] != row["regime"]
        ]
        report.append(
            {
                "candidate": candidate,
                "months": len(labeled),
                "agreement_rate": _round4(agreements / len(usable)) if usable else 0.0,
                "distribution": dict(sorted(Counter(row["regime"] for row in labeled).items())),
                "regimes": _regime_summary(labeled),
                "divergences": divergences,
                "panic_months": [row for row in divergences if row["candidate_regime"] == Regime.PANIC.value],
            }
        )
    return report


def diagnose_underperform_cause(row: Mapping, pick_returns: Sequence[Mapping]) -> str:
    strategy_ret = float(row.get("strategy_ret", row.get("ret", 0.0)) or 0.0)
    benchmark_ret = float(row.get("benchmark_ret", 0.0) or 0.0)
    excess = float(row.get("excess", strategy_ret - benchmark_ret) or 0.0)
    rets = [float(p.get("ret", 0.0) or 0.0) for p in pick_returns]
    min_ret = min(rets) if rets else 0.0
    negative_share = sum(1 for ret in rets if ret < 0) / len(rets) if rets else 0.0

    if benchmark_ret >= 0.10 and strategy_ret > 0 and excess <= -0.05:
        return "benchmark_rally_lag"
    if min_ret <= -0.20:
        return "single_name_drag"
    if strategy_ret < 0 and negative_share >= 0.60:
        return "broad_pick_drawdown"
    if benchmark_ret > 0 and strategy_ret > 0:
        return "upside_capture_lag"
    return "mixed_underperformance"


def _price_at(df: pd.DataFrame | None, at: pd.Timestamp) -> float | None:
    if df is None:
        return None
    w = df[df.index <= at]
    return float(w["adj_close"].iloc[-1]) if not w.empty else None


def _avg_scores(picks: Sequence[object], allowed: set[str] | None = None) -> dict[str, float]:
    buckets: dict[str, list[float]] = defaultdict(list)
    for pick in picks:
        for key, val in getattr(pick, "scores", {}).items():
            if allowed is not None and key not in allowed:
                continue
            buckets[key].append(float(val))
    return {key: _round4(sum(vals) / len(vals)) for key, vals in sorted(buckets.items()) if vals}


def top_factor_scores(
    scores: Mapping[str, float], n: int = 4, allowed: set[str] | None = None
) -> list[dict]:
    return [
        {"algo": key, "avg_score": _round4(val)}
        for key, val in sorted(
            ((key, val) for key, val in scores.items() if allowed is None or key in allowed),
            key=lambda kv: (-kv[1], kv[0]),
        )[:n]
    ]


def build_underperform_research(
    rows: Sequence[Mapping],
    panel: Mapping[str, pd.DataFrame],
    sector_of: Mapping[str, str],
    candidates: Sequence[str],
    top_n: int,
    sector_cap: int,
    slippage_bps: float,
) -> list[dict]:
    """Reconstruct pick/factor details for months where strategy did not beat BIST."""
    from app.modules.pipeline.engine import run_at
    from app.modules.pipeline.selection import select_sector_aware
    from app.modules.strategy.builtin import MOMENTUM_BREAKOUT

    round_trip_cost = 2 * slippage_bps / 10_000.0
    scoring_ids = set(MOMENTUM_BREAKOUT.scoring_algos)
    underperform = [row for row in rows if not row.get("beat_benchmark")]
    details: list[dict] = []
    by_date = {row["date"]: row for row in rows}
    dates = [pd.Timestamp(row["date"]) for row in rows]

    for row in underperform:
        t = pd.Timestamp(row["date"])
        try:
            idx = dates.index(t)
        except ValueError:
            continue
        if idx + 1 >= len(dates):
            continue
        t_next = dates[idx + 1]
        # t+1 execution — mirror engine.py so pick-level returns reconcile
        # with the stored month returns (bench calendar drives the shift).
        from app.modules.backtest.engine import _next_trading_day
        from app.modules.market_data.repository import BENCHMARK

        bench_idx = panel[BENCHMARK].index if BENCHMARK in panel else None
        d_enter = (_next_trading_day(bench_idx, t) or t) if bench_idx is not None else t
        d_exit = (_next_trading_day(bench_idx, t_next) or t_next) if bench_idx is not None else t_next
        scored = run_at(dict(panel), dict(sector_of), list(candidates), t)
        picks = select_sector_aware(scored, top_n, sector_cap)

        pick_rows: list[dict] = []
        for pick in picks:
            df = panel.get(pick.symbol)
            entry = _price_at(df, d_enter)
            exit_ = _price_at(df, d_exit)
            ret = (exit_ / entry - 1.0 - round_trip_cost) if entry and exit_ and entry > 0 else 0.0
            top_scores = top_factor_scores(getattr(pick, "scores", {}), 3, scoring_ids)
            pick_rows.append(
                {
                    "symbol": pick.symbol,
                    "sector": pick.sector,
                    "ret": _round4(ret),
                    "combined_score": pick.combined_score,
                    "label": pick.label,
                    "top_scores": top_scores,
                    "veto_reasons": list(pick.veto_reasons),
                }
            )

        avg_scores = _avg_scores(picks, scoring_ids)
        worst = sorted(pick_rows, key=lambda p: (p["ret"], p["symbol"]))[:3]
        best = sorted(pick_rows, key=lambda p: (-p["ret"], p["symbol"]))[:3]
        details.append(
            {
                "date": row["date"],
                "next_date": by_date.get(str(t_next.date()), {}).get("date", str(t_next.date())),
                "regime": row.get("regime"),
                "strategy_ret": row["strategy_ret"],
                "benchmark_ret": row["benchmark_ret"],
                "excess": row["excess"],
                "verdict": row["verdict"],
                "cause": diagnose_underperform_cause(row, pick_rows),
                "worst_picks": worst,
                "best_picks": best,
                "avg_factor_scores": avg_scores,
                "top_avg_factors": top_factor_scores(avg_scores, 5),
                "picks": pick_rows,
            }
        )
    return details


def build_diagnostics_payload(
    run: Mapping,
    benchmark: pd.DataFrame | None = None,
    fx: pd.DataFrame | None = None,
) -> dict:
    rebalances = list(run.get("rebalances") or [])
    monthly = _infer_missing_regimes(_monthly_rows(rebalances), benchmark, fx)
    candidate_labels = _candidate_labels_by_month(monthly, benchmark, fx, DEFAULT_REGIME_CANDIDATES)
    monthly = _attach_candidate_regimes(monthly, candidate_labels, DEFAULT_REGIME_CANDIDATES)
    return {
        "strategy_id": run.get("strategy_id", "momentum_breakout"),
        "start": _date_str(run.get("start")) if run.get("start") else None,
        "end": _date_str(run.get("end")) if run.get("end") else None,
        "summary": _summarize_period(monthly),
        "monthly": monthly,
        "yearly": _yearly_summary(monthly),
        "regimes": _regime_summary(monthly),
        "regime_candidates": _candidate_report_from_labels(monthly, candidate_labels, DEFAULT_REGIME_CANDIDATES),
        "regime_candidate_tests": candidate_regime_tests(monthly, benchmark, fx),
    }
