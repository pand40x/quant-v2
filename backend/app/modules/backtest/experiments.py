"""Research-only backtest variants for diagnosed weak-month causes.

The standardized production backtest remains unchanged. This module evaluates
small, named variants against the same monthly frames so we can reject or promote
ideas based on evidence instead of intuition.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import numpy as np

from app.core.config import settings
from app.core.db import init_db
from app.modules.backtest.calibration import (
    ALGO_IDS,
    DEFAULT_W,
    FACTOR_IDS,
    Frame,
    _frame_period,
    _years,
    precompute_frames,
    precompute_frames_factors,
    split,
    weights_dict,
)
from app.modules.backtest.metrics import beta_alpha, metrics_from_monthly
from app.modules.strategy.risk_adjustments import inverse_vol_weights


@dataclass(frozen=True, slots=True)
class CandidateSpec:
    name: str
    family: str
    hypothesis: str
    frame_set: str = "base"
    top_n: int = settings.backtest_top_n
    cap: int = settings.backtest_sector_cap
    buy_threshold: float | None = None
    atr_exclude_above: float | None = None
    atr_veto_above: float | None = None
    atr_penalty_above: float | None = None
    atr_penalty_per_pct: float | None = None
    weights: tuple[float, ...] | None = None
    algo_ids: tuple[str, ...] = tuple(ALGO_IDS)


def _round4(value: float) -> float:
    return round(float(value), 4)


def period_returns_variant(
    frames: list[Frame],
    w: np.ndarray,
    top_n: int,
    cap: int,
    buy_threshold: float | None = None,
    atr_exclude_above: float | None = None,
    atr_veto_above: float | None = None,
    atr_penalty_above: float | None = None,
    atr_penalty_per_pct: float | None = None,
) -> tuple[list[float], list[float]]:
    denom = w.sum()
    buy_thr = settings.label_buy if buy_threshold is None else buy_threshold
    port, bench = [], []
    for f in frames:
        sf = np.where(np.isnan(f.scores), 0.0, f.scores)
        combined = (sf * w).sum(axis=1) / denom
        penalty_above = settings.atr_score_penalty_above if atr_penalty_above is None else atr_penalty_above
        penalty_per_pct = (
            settings.atr_score_penalty_per_pct if atr_penalty_per_pct is None else atr_penalty_per_pct
        )
        if penalty_per_pct > 0:
            atr = np.where(np.isfinite(f.atr_pct), f.atr_pct, penalty_above)
            combined = np.maximum(
                0.0,
                combined - np.maximum(0.0, atr - penalty_above) * penalty_per_pct,
            )

        capv = np.full(combined.shape, 100.0)
        if f.regime == "PANIC":
            capv = np.minimum(capv, settings.veto_panic_cap)
        if f.regime == "BEAR":
            capv = np.minimum(capv, settings.veto_bear_cap)
        high_vol = np.isfinite(f.atr_pct) & (f.atr_pct > settings.high_vol_atr_pct)
        capv = np.where(high_vol, np.minimum(capv, settings.veto_high_vol_cap), capv)
        if atr_veto_above is not None:
            variant_hv = np.isfinite(f.atr_pct) & (f.atr_pct > atr_veto_above)
            capv = np.where(variant_hv, np.minimum(capv, buy_thr - 0.01), capv)
        combined = np.minimum(combined, capv)
        if atr_exclude_above is not None:
            excluded = np.isfinite(f.atr_pct) & (f.atr_pct > atr_exclude_above)
            combined = np.where(excluded, -1.0, combined)

        order = np.lexsort((f.symbol_codes, -combined))
        picks: list[int] = []
        per_sector: dict[int, int] = {}
        for idx in order:
            if combined[idx] < buy_thr:
                break
            sector = int(f.sector_codes[idx])
            if per_sector.get(sector, 0) >= cap:
                continue
            picks.append(idx)
            per_sector[sector] = per_sector.get(sector, 0) + 1
            if len(picks) >= top_n:
                break
        if len(picks) < top_n:
            chosen = set(picks)
            for idx in order:
                if idx in chosen or combined[idx] < buy_thr:
                    continue
                picks.append(idx)
                if len(picks) >= top_n:
                    break
        if picks and settings.position_sizing == "inverse_vol":
            vols = (
                [float(f.realized_vol[i]) for i in picks]
                if f.realized_vol is not None
                else [None] * len(picks)
            )
            sizing = inverse_vol_weights(vols)
            port.append(
                float(
                    sum(
                        weight * float(f.fwd_ret[i])
                        for weight, i in zip(sizing, picks, strict=True)
                    )
                )
            )
        else:
            port.append(float(f.fwd_ret[picks].mean()) if picks else 0.0)
        bench.append(float(f.bench_ret))
    return port, bench


def summarize_variant(
    name: str,
    port: list[float],
    bench: list[float],
    years: float,
    turnover: float | None = None,
) -> dict:
    metrics = metrics_from_monthly(port, years)
    bmetrics = metrics_from_monthly(bench, years)
    metrics.update(beta_alpha(port, bench))
    metrics["excess_cagr"] = _round4(metrics["cagr"] - bmetrics["cagr"])
    excess = [p - b for p, b in zip(port, bench, strict=False)]
    beat_months = sum(1 for x in excess if x > 0)
    out = {
        "variant": name,
        "metrics": metrics,
        "benchmark_metrics": bmetrics,
        "beat_months": beat_months,
        "beat_rate": _round4(beat_months / len(excess)) if excess else 0.0,
        "underperform_months": len(excess) - beat_months,
        "avg_excess": _round4(sum(excess) / len(excess)) if excess else 0.0,
        "worst_excess": _round4(min(excess)) if excess else 0.0,
        "best_excess": _round4(max(excess)) if excess else 0.0,
    }
    if turnover is not None:
        out["turnover"] = round(float(turnover), 3)
    return out


def evaluate_variant(
    name: str,
    frames: list[Frame],
    w: np.ndarray,
    top_n: int,
    cap: int,
    buy_threshold: float | None = None,
    atr_exclude_above: float | None = None,
    atr_veto_above: float | None = None,
    atr_penalty_above: float | None = None,
    atr_penalty_per_pct: float | None = None,
) -> dict:
    port, bench = period_returns_variant(
        frames, w, top_n, cap,
        buy_threshold=buy_threshold,
        atr_exclude_above=atr_exclude_above,
        atr_veto_above=atr_veto_above,
        atr_penalty_above=atr_penalty_above,
        atr_penalty_per_pct=atr_penalty_per_pct,
    )
    return summarize_variant(name, port, bench, _years(frames))


def _decision(variant: dict, baseline: dict) -> dict:
    dm = variant["metrics"]
    bm = baseline["metrics"]
    improves_risk = dm["max_drawdown"] >= bm["max_drawdown"] and variant["worst_excess"] >= baseline["worst_excess"]
    improves_return = dm["sharpe"] >= bm["sharpe"] + 0.10 or dm["cagr"] >= bm["cagr"] + 0.05
    improves_problem = variant["underperform_months"] < baseline["underperform_months"]
    return {
        "beats_baseline": bool(improves_risk and (improves_return or improves_problem)),
        "delta_sharpe": round(dm["sharpe"] - bm["sharpe"], 3),
        "delta_cagr": _round4(dm["cagr"] - bm["cagr"]),
        "delta_max_drawdown": _round4(dm["max_drawdown"] - bm["max_drawdown"]),
        "delta_underperform_months": variant["underperform_months"] - baseline["underperform_months"],
        "delta_worst_excess": _round4(variant["worst_excess"] - baseline["worst_excess"]),
    }


def weights_with_multipliers(
    algo_ids: list[str] | tuple[str, ...],
    base_w: np.ndarray,
    multipliers: dict[str, float],
) -> np.ndarray:
    """Tilt named factor weights, then normalize back to the original total."""
    w = np.asarray(base_w, dtype=float).copy()
    target_sum = float(w.sum())
    for i, algo_id in enumerate(algo_ids):
        if algo_id in multipliers:
            w[i] *= float(multipliers[algo_id])
    w = np.clip(w, 0.0, None)
    if w.sum() <= 0:
        return np.asarray(base_w, dtype=float).copy()
    return w * (target_sum / float(w.sum()))


def _factor_sleeve_weights(sleeve_weight: float, gross_share: float, low_vol_share: float) -> np.ndarray:
    total = float(DEFAULT_W.sum())
    base = DEFAULT_W * (1.0 - sleeve_weight)
    split_sum = gross_share + low_vol_share
    if split_sum <= 0:
        extras = np.zeros(2, dtype=float)
    else:
        extras = np.array([gross_share, low_vol_share], dtype=float) / split_sum * total * sleeve_weight
    return np.r_[base, extras]


def _fmt_number(value: float) -> str:
    return str(value).replace(".", "p").replace("-", "m")


def generate_candidate_specs() -> list[CandidateSpec]:
    """Generate a deliberately broad, research-only hypothesis space."""
    specs: list[CandidateSpec] = []

    def add(
        name: str,
        family: str,
        hypothesis: str,
        *,
        frame_set: str = "base",
        top_n: int = settings.backtest_top_n,
        cap: int = settings.backtest_sector_cap,
        buy_threshold: float | None = None,
        weights: np.ndarray | None = None,
        algo_ids: list[str] | tuple[str, ...] | None = None,
        atr_exclude_above: float | None = None,
        atr_veto_above: float | None = None,
        atr_penalty_above: float | None = None,
        atr_penalty_per_pct: float | None = None,
    ) -> None:
        ids = tuple(algo_ids or (FACTOR_IDS if frame_set == "factor" else ALGO_IDS))
        w = np.asarray(weights if weights is not None else DEFAULT_W, dtype=float)
        specs.append(
            CandidateSpec(
                name=name,
                family=family,
                hypothesis=hypothesis,
                frame_set=frame_set,
                top_n=top_n,
                cap=cap,
                buy_threshold=buy_threshold,
                atr_exclude_above=atr_exclude_above,
                atr_veto_above=atr_veto_above,
                atr_penalty_above=atr_penalty_above,
                atr_penalty_per_pct=atr_penalty_per_pct,
                weights=tuple(float(x) for x in w),
                algo_ids=ids,
            )
        )

    for top_n in (6, 8, 10, 12, 14, 16):
        for cap in (1, 2, 3, 4):
            for buy_threshold in (35.0, 38.0, 40.0, 42.0, 45.0):
                if (
                    top_n == settings.backtest_top_n
                    and cap == settings.backtest_sector_cap
                    and buy_threshold == settings.label_buy
                ):
                    continue
                add(
                    f"sel_top{top_n}_cap{cap}_buy{_fmt_number(buy_threshold)}",
                    "selection_grid",
                    "Problemin seçim eşiği/yoğunluk/sector-cap kaynaklı olup olmadığını test eder.",
                    top_n=top_n,
                    cap=cap,
                    buy_threshold=buy_threshold,
                )

    atr_thresholds = (3.5, 4.0, 4.5, 5.0, 5.5, 6.0)
    for top_n in (6, 8, 10, 12):
        for cap in (1, 2, 3):
            for threshold in atr_thresholds:
                add(
                    f"atr_exclude_gt{_fmt_number(threshold)}_top{top_n}_cap{cap}",
                    "tail_guard",
                    "Tek hisse sürüklemesini ATR hard-exclusion ile bastırmayı dener.",
                    top_n=top_n,
                    cap=cap,
                    atr_exclude_above=threshold,
                )
                add(
                    f"atr_veto_gt{_fmt_number(threshold)}_top{top_n}_cap{cap}",
                    "tail_guard",
                    "Yüksek ATR isimleri tamamen silmeden BUY eşiği altına kapatmayı dener.",
                    top_n=top_n,
                    cap=cap,
                    atr_veto_above=threshold,
                )

    for top_n in (8, 10, 12):
        for cap in (2, 3):
            for threshold in atr_thresholds:
                for penalty in (6.0, 10.0, 14.0, 20.0):
                    add(
                        f"atr_pen_gt{_fmt_number(threshold)}_p{_fmt_number(penalty)}_top{top_n}_cap{cap}",
                        "tail_guard",
                        "ATR'yi keskin veto yerine skor cezası olarak kullanır.",
                        top_n=top_n,
                        cap=cap,
                        atr_penalty_above=threshold,
                        atr_penalty_per_pct=penalty,
                    )

    tilt_defs = [
        (
            "tail_deaccel",
            "Kısa momentum/ivme kalabalığını azaltıp residual ve uzun trendi öne alır.",
            {
                "momentum_acceleration": 0.45,
                "short_momentum_3_1": 0.45,
                "mean_reversion_rsi": 0.75,
                "residual_momentum": 1.45,
                "trend_leaders": 1.15,
                "fifty_two_week": 1.10,
            },
        ),
        (
            "rally_capture",
            "BIST ralli aylarında breakout ve sektör rotasyonu yakalamasını artırır.",
            {
                "sector_rotation_short": 1.40,
                "relative_breakout_vs_index": 1.60,
                "trend_leaders": 1.20,
                "momentum_12_1": 0.90,
                "mean_reversion_rsi": 0.70,
            },
        ),
        (
            "benchmark_beta",
            "Endeksle birlikte koşan trend liderlerini büyütüp düşük katkılı kısa sinyalleri kısar.",
            {
                "trend_leaders": 1.35,
                "sector_rotation_short": 1.20,
                "fifty_two_week": 1.15,
                "short_momentum_3_1": 0.65,
                "mean_reversion_rsi": 0.65,
            },
        ),
        (
            "residual_defensive",
            "Tek haber/kalabalık momentum yerine residual momentum ağırlığını büyütür.",
            {
                "residual_momentum": 1.70,
                "momentum_acceleration": 0.65,
                "short_momentum_3_1": 0.60,
                "relative_breakout_vs_index": 0.85,
            },
        ),
        (
            "long_trend_core",
            "Daha yavaş trend çekirdeğini büyütüp whipsaw üreten kısa sinyalleri azaltır.",
            {
                "momentum_12_1": 1.20,
                "trend_leaders": 1.25,
                "fifty_two_week": 1.20,
                "momentum_acceleration": 0.60,
                "short_momentum_3_1": 0.60,
            },
        ),
        (
            "rally_without_tail",
            "Ralli yakalama faktörlerini artırırken yüksek kuyruk üreten ivmeyi kısar.",
            {
                "sector_rotation_short": 1.30,
                "relative_breakout_vs_index": 1.50,
                "trend_leaders": 1.15,
                "momentum_acceleration": 0.55,
                "short_momentum_3_1": 0.55,
            },
        ),
        (
            "contrarian_trim",
            "Mean-reversion sinyalinin aykırı pick etkisini azaltır.",
            {
                "mean_reversion_rsi": 0.35,
                "momentum_12_1": 1.08,
                "trend_leaders": 1.08,
                "residual_momentum": 1.20,
            },
        ),
        (
            "broad_breakout",
            "Trend, 52 haftalık kırılım ve benchmark breakout sinyallerini birlikte büyütür.",
            {
                "trend_leaders": 1.18,
                "fifty_two_week": 1.25,
                "relative_breakout_vs_index": 1.75,
                "sector_rotation_short": 1.15,
                "short_momentum_3_1": 0.70,
            },
        ),
    ]
    for tilt_name, hypothesis, multipliers in tilt_defs:
        tilted = weights_with_multipliers(ALGO_IDS, DEFAULT_W, multipliers)
        for top_n in (8, 10, 12):
            for cap in (2, 3):
                for buy_threshold in (38.0, 40.0, 42.0):
                    add(
                        f"tilt_{tilt_name}_top{top_n}_cap{cap}_buy{_fmt_number(buy_threshold)}",
                        "factor_tilt",
                        hypothesis,
                        top_n=top_n,
                        cap=cap,
                        buy_threshold=buy_threshold,
                        weights=tilted,
                        algo_ids=ALGO_IDS,
                    )

    wake_up_defs = [
        (
            "early_accel",
            "Uzun momentum gecikmesini azaltıp yeni hızlanan hisseleri yakalamayı dener.",
            {
                "momentum_12_1": 0.65,
                "fifty_two_week": 0.85,
                "momentum_acceleration": 1.85,
                "short_momentum_3_1": 1.45,
                "relative_breakout_vs_index": 1.65,
                "sector_rotation_short": 1.25,
                "mean_reversion_rsi": 0.55,
            },
        ),
        (
            "fresh_breakout",
            "Endeksten bağımsız taze kırılım ve sektör uyanışını uzun geçmişe üstün tutar.",
            {
                "momentum_12_1": 0.70,
                "trend_leaders": 1.15,
                "relative_breakout_vs_index": 2.10,
                "sector_rotation_short": 1.45,
                "short_momentum_3_1": 1.20,
                "residual_momentum": 1.20,
            },
        ),
        (
            "rally_breadth",
            "Genişleyen ralli dönemlerinde sektör rotasyonu ve benchmark kırılımını büyütür.",
            {
                "sector_rotation_short": 1.70,
                "relative_breakout_vs_index": 1.55,
                "trend_leaders": 1.25,
                "fifty_two_week": 1.05,
                "mean_reversion_rsi": 0.50,
            },
        ),
        (
            "late_joiners",
            "Yeni uyanan ama 12-1 geçmişi henüz güçlü olmayan hisseleri daha erken içeri alır.",
            {
                "momentum_12_1": 0.55,
                "fifty_two_week": 0.70,
                "momentum_acceleration": 2.10,
                "short_momentum_3_1": 1.70,
                "relative_breakout_vs_index": 1.35,
                "residual_momentum": 1.10,
                "mean_reversion_rsi": 0.45,
            },
        ),
    ]
    for tilt_name, hypothesis, multipliers in wake_up_defs:
        tilted = weights_with_multipliers(ALGO_IDS, DEFAULT_W, multipliers)
        for top_n in (8, 10, 12, 14):
            for cap in (2, 3, 4):
                for buy_threshold in (35.0, 38.0, 40.0, 42.0):
                    add(
                        f"wake_{tilt_name}_top{top_n}_cap{cap}_buy{_fmt_number(buy_threshold)}",
                        "wake_up_tilt",
                        hypothesis,
                        top_n=top_n,
                        cap=cap,
                        buy_threshold=buy_threshold,
                        weights=tilted,
                        algo_ids=ALGO_IDS,
                    )

    sleeve_splits = [
        ("balanced", 0.50, 0.50, "Quality ve low-vol faktörlerini dengeli sleeve olarak ekler."),
        ("lowvol_defensive", 0.25, 0.75, "Tek hisse kuyruğunu low-vol kalite filtresiyle bastırır."),
        ("quality_anchor", 0.75, 0.25, "Kısa momentum picks'lerini kalite çıpasıyla dengeler."),
        ("quality_only", 1.00, 0.00, "Gross-profitability sleeve tek başına değer katıyor mu bakar."),
        ("lowvol_only", 0.00, 1.00, "Low-vol sleeve tek başına drawdown/aylık lag sorununu azaltıyor mu bakar."),
    ]
    for sleeve_weight in (0.03, 0.05, 0.08, 0.12, 0.16):
        for split_name, gross_share, low_vol_share, hypothesis in sleeve_splits:
            w = _factor_sleeve_weights(sleeve_weight, gross_share, low_vol_share)
            for top_n in (8, 10, 12, 14):
                for cap in (2, 3):
                    for buy_threshold in (38.0, 40.0, 42.0):
                        add(
                            (
                                f"sleeve_{split_name}_{_fmt_number(sleeve_weight)}"
                                f"_top{top_n}_cap{cap}_buy{_fmt_number(buy_threshold)}"
                            ),
                            "quality_lowvol_sleeve",
                            hypothesis,
                            frame_set="factor",
                            top_n=top_n,
                            cap=cap,
                            buy_threshold=buy_threshold,
                            weights=w,
                            algo_ids=FACTOR_IDS,
                        )

    return specs


def _spec_weights(spec: CandidateSpec) -> np.ndarray:
    return np.asarray(spec.weights if spec.weights is not None else DEFAULT_W, dtype=float)


def _spec_payload(spec: CandidateSpec) -> dict:
    payload = {
        "name": spec.name,
        "family": spec.family,
        "hypothesis": spec.hypothesis,
        "frame_set": spec.frame_set,
        "top_n": spec.top_n,
        "sector_cap": spec.cap,
        "buy_threshold": spec.buy_threshold if spec.buy_threshold is not None else settings.label_buy,
        "atr_exclude_above": spec.atr_exclude_above,
        "atr_veto_above": spec.atr_veto_above,
        "atr_penalty_above": spec.atr_penalty_above,
        "atr_penalty_per_pct": spec.atr_penalty_per_pct,
    }
    if spec.family in {"factor_tilt", "quality_lowvol_sleeve", "wake_up_tilt"}:
        payload["weights"] = weights_dict(_spec_weights(spec), list(spec.algo_ids))
    return payload


def _evaluate_spec(spec: CandidateSpec, frames: list[Frame], name: str | None = None) -> dict:
    return evaluate_variant(
        name or spec.name,
        frames,
        _spec_weights(spec),
        spec.top_n,
        spec.cap,
        buy_threshold=spec.buy_threshold,
        atr_exclude_above=spec.atr_exclude_above,
        atr_veto_above=spec.atr_veto_above,
        atr_penalty_above=spec.atr_penalty_above,
        atr_penalty_per_pct=spec.atr_penalty_per_pct,
    )


def _metric_delta(variant: dict, baseline: dict) -> dict:
    vm = variant["metrics"]
    bm = baseline["metrics"]
    return {
        "total_return": _round4(vm["total_return"] - bm["total_return"]),
        "cagr": _round4(vm["cagr"] - bm["cagr"]),
        "sharpe": round(float(vm["sharpe"] - bm["sharpe"]), 3),
        "max_drawdown": _round4(vm["max_drawdown"] - bm["max_drawdown"]),
        "avg_excess": _round4(variant["avg_excess"] - baseline["avg_excess"]),
        "worst_excess": _round4(variant["worst_excess"] - baseline["worst_excess"]),
        "beat_months": variant["beat_months"] - baseline["beat_months"],
        "underperform_months": variant["underperform_months"] - baseline["underperform_months"],
    }


def _fold_chunks(frames: list[Frame], folds: int = 3) -> list[list[Frame]]:
    if not frames:
        return []
    size = max(1, len(frames) // folds)
    chunks = []
    for i in range(folds):
        start = i * size
        end = (i + 1) * size if i < folds - 1 else len(frames)
        chunk = frames[start:end]
        if len(chunk) >= 2:
            chunks.append(chunk)
    return chunks


def robust_decision(full_delta: dict, test_delta: dict, fold_deltas: list[dict]) -> dict:
    positive_folds = sum(1 for delta in fold_deltas if delta.get("sharpe", 0.0) > 0.0)
    required_folds = 2 if len(fold_deltas) >= 3 else max(1, len(fold_deltas))
    last_fold = fold_deltas[-1] if fold_deltas else {}

    checks = {
        "oos_sharpe_margin": test_delta.get("sharpe", 0.0) >= 0.10,
        "oos_problem_not_worse": test_delta.get("underperform_months", 0) <= 0,
        "oos_risk_not_worse": (
            test_delta.get("max_drawdown", 0.0) >= -0.03
            and test_delta.get("worst_excess", 0.0) >= -0.03
        ),
        "fold_support": positive_folds >= required_folds,
        "recent_fold_not_broken": (
            not fold_deltas
            or (
                last_fold.get("sharpe", 0.0) >= -0.10
                and last_fold.get("max_drawdown", 0.0) >= -0.03
            )
        ),
        "full_window_not_worse": (
            full_delta.get("sharpe", 0.0) >= 0.0
            and full_delta.get("cagr", 0.0) >= -0.02
            and full_delta.get("max_drawdown", 0.0) >= -0.04
        ),
        "full_problem_not_worse": full_delta.get("underperform_months", 0) <= 0,
    }
    score = (
        2.5 * test_delta.get("sharpe", 0.0)
        + 0.7 * full_delta.get("sharpe", 0.0)
        + 0.15 * positive_folds
        - 0.05 * max(0, test_delta.get("underperform_months", 0))
        + 1.5 * test_delta.get("max_drawdown", 0.0)
        + 1.0 * test_delta.get("worst_excess", 0.0)
    )
    failed = [name for name, ok in checks.items() if not ok]
    screen_pass = all(checks.values())
    return {
        # This module searches hundreds/thousands of ideas on the same test
        # slice. It may nominate a hypothesis, never adopt one. Adoption must
        # be rerun through the preregistered calibration validation/test gate.
        "adopt": False,
        "screen_pass": screen_pass,
        "score": round(float(score), 4),
        "checks": checks,
        "failed_checks": failed,
        "adoption_blocker": "exploratory_multiple_testing_requires_fresh_calibration_gate",
        "positive_folds": positive_folds,
        "folds": len(fold_deltas),
    }


def _baseline_pack(frames: list[Frame], spec: CandidateSpec) -> dict:
    train, test = split(frames, 0.6, embargo=1)
    fold_chunks = _fold_chunks(frames)
    return {
        "full": _evaluate_spec(spec, frames, "baseline"),
        "train": _evaluate_spec(spec, train, "baseline_train"),
        "test": _evaluate_spec(spec, test, "baseline_test"),
        "folds": [_evaluate_spec(spec, chunk, f"baseline_fold_{i}") for i, chunk in enumerate(fold_chunks, start=1)],
        "fold_chunks": fold_chunks,
    }


def _evaluate_candidate_against_baseline(
    spec: CandidateSpec,
    frames: list[Frame],
    baseline: dict,
) -> dict:
    train, test = split(frames, 0.6, embargo=1)
    fold_chunks = baseline["fold_chunks"]
    full = _evaluate_spec(spec, frames)
    train_summary = _evaluate_spec(spec, train, f"{spec.name}_train")
    test_summary = _evaluate_spec(spec, test, f"{spec.name}_test")

    fold_results = []
    fold_deltas = []
    for i, chunk in enumerate(fold_chunks):
        candidate_fold = _evaluate_spec(spec, chunk, f"{spec.name}_fold_{i + 1}")
        delta = _metric_delta(candidate_fold, baseline["folds"][i])
        fold_results.append({"fold": i + 1, "summary": candidate_fold, "delta": delta})
        fold_deltas.append(delta)

    full_delta = _metric_delta(full, baseline["full"])
    train_delta = _metric_delta(train_summary, baseline["train"])
    test_delta = _metric_delta(test_summary, baseline["test"])
    decision = robust_decision(full_delta, test_delta, fold_deltas)
    return {
        "spec": _spec_payload(spec),
        "metrics": {"full": full, "train": train_summary, "test": test_summary},
        "deltas": {"full": full_delta, "train": train_delta, "test": test_delta, "folds": fold_deltas},
        "folds": fold_results,
        "decision": decision,
    }


def _family_summary(evaluated: list[dict]) -> list[dict]:
    counts = Counter(item["spec"]["family"] for item in evaluated)
    out = []
    for family, tested in sorted(counts.items()):
        items = [item for item in evaluated if item["spec"]["family"] == family]
        best = min(items, key=lambda item: (-item["decision"]["score"], item["spec"]["name"]))
        best_full = min(
            items, key=lambda item: (-item["deltas"]["full"]["sharpe"], item["spec"]["name"])
        )
        out.append(
            {
                "family": family,
                "tested": tested,
                "screen_passes": sum(
                    1 for item in items if item["decision"]["screen_pass"]
                ),
                "best_by_robust_score": best["spec"]["name"],
                "best_score": best["decision"]["score"],
                "best_test_delta_sharpe": best["deltas"]["test"]["sharpe"],
                "best_full_window_variant": best_full["spec"]["name"],
                "best_full_delta_sharpe": best_full["deltas"]["full"]["sharpe"],
            }
        )
    return out


async def run_broad_underperformance_search(limit: int = 30) -> dict:
    await init_db()
    base_frames = await precompute_frames(years=settings.backtest_years)
    factor_frames = await precompute_frames_factors(years=settings.backtest_years)

    base_baseline = CandidateSpec(
        name=f"baseline_top{settings.backtest_top_n}_cap{settings.backtest_sector_cap}",
        family="baseline",
        hypothesis="Mevcut üretim seçim mimarisi.",
        top_n=settings.backtest_top_n,
        cap=settings.backtest_sector_cap,
        weights=tuple(float(x) for x in DEFAULT_W),
        algo_ids=tuple(ALGO_IDS),
    )
    factor_baseline_w = np.r_[DEFAULT_W, np.zeros(max(0, len(FACTOR_IDS) - len(DEFAULT_W)))]
    factor_baseline = CandidateSpec(
        name=f"baseline_factor_frame_top{settings.backtest_top_n}_cap{settings.backtest_sector_cap}",
        family="baseline",
        hypothesis="Faktör frame üzerinde mevcut üretim ağırlıkları; yeni faktör ağırlıkları sıfır.",
        frame_set="factor",
        top_n=settings.backtest_top_n,
        cap=settings.backtest_sector_cap,
        weights=tuple(float(x) for x in factor_baseline_w),
        algo_ids=tuple(FACTOR_IDS),
    )
    frames_by_set = {"base": base_frames, "factor": factor_frames}
    baselines = {
        "base": _baseline_pack(base_frames, base_baseline),
        "factor": _baseline_pack(factor_frames, factor_baseline),
    }

    evaluated = []
    skipped = []
    for spec in generate_candidate_specs():
        frames = frames_by_set.get(spec.frame_set, [])
        if not frames:
            skipped.append({"name": spec.name, "reason": "no_frames"})
            continue
        if len(_spec_weights(spec)) != frames[0].scores.shape[1]:
            skipped.append({"name": spec.name, "reason": "weight_frame_mismatch"})
            continue
        evaluated.append(_evaluate_candidate_against_baseline(spec, frames, baselines[spec.frame_set]))

    ranked = sorted(
        evaluated,
        key=lambda item: (
            item["decision"]["screen_pass"],
            item["decision"]["score"],
            item["deltas"]["test"]["sharpe"],
            item["deltas"]["full"]["sharpe"],
            item["spec"]["name"],
        ),
        reverse=True,
    )
    best_full_window = sorted(
        evaluated,
        key=lambda item: (
            item["deltas"]["full"]["sharpe"],
            item["deltas"]["full"]["cagr"],
            item["spec"]["name"],
        ),
        reverse=True,
    )
    full_window_traps = [
        item for item in best_full_window
        if item["deltas"]["full"]["sharpe"] > 0.20
        and not item["decision"]["screen_pass"]
    ]
    watchlist = [
        item for item in ranked
        if (
            not item["decision"]["screen_pass"]
            and item["deltas"]["test"]["sharpe"] > 0.0
            and item["decision"]["checks"]["fold_support"]
            and item["deltas"]["test"]["max_drawdown"] >= -0.04
        )
    ]
    return {
        "experiment": "broad_underperformance_search",
        "n_frames": len(base_frames),
        "factor_n_frames": len(factor_frames),
        "period": _frame_period(base_frames),
        "candidate_count": len(generate_candidate_specs()),
        "evaluated_count": len(evaluated),
        "skipped": skipped,
        "decision_policy": {
            "screen_checks": [
                "test Sharpe delta >= +0.10",
                "test underperform-month count not worse",
                "test max drawdown and worst monthly excess not materially worse",
                "at least 2 of 3 contiguous folds positive on Sharpe delta",
                "latest fold not broken",
                "full window not worse",
            ],
            "adoption_blocker": (
                "exploratory multiple testing; rerun a nominated hypothesis "
                "through fresh calibration validation/test + DSR"
            ),
        },
        "performance_evidence_valid": False,
        "baseline": baselines["base"]["full"],
        "factor_frame_baseline": baselines["factor"]["full"],
        "family_summary": _family_summary(evaluated),
        "adoptable": [],
        "screen_passes": [item for item in ranked if item["decision"]["screen_pass"]][:10],
        "watchlist": watchlist[:10],
        "ranked": ranked[:limit],
        "best_full_window": best_full_window[:10],
        "full_window_traps": full_window_traps[:10],
    }


async def run_underperformance_experiments() -> dict:
    await init_db()
    frames = await precompute_frames(years=settings.backtest_years)
    variants = [
        evaluate_variant(
            f"baseline_top{settings.backtest_top_n}_cap{settings.backtest_sector_cap}",
            frames,
            DEFAULT_W,
            settings.backtest_top_n,
            settings.backtest_sector_cap,
        ),
        evaluate_variant("diversify_top10_cap2", frames, DEFAULT_W, 10, 2),
        evaluate_variant("diversify_top12_cap2", frames, DEFAULT_W, 12, 2),
        evaluate_variant("sector_tighter_top8_cap1", frames, DEFAULT_W, 8, 1),
        evaluate_variant("sector_looser_top8_cap3", frames, DEFAULT_W, 8, 3),
        evaluate_variant("atr_exclude_gt4_5_top8", frames, DEFAULT_W, 8, 2, atr_exclude_above=4.5),
        evaluate_variant("atr_exclude_gt5_top8", frames, DEFAULT_W, 8, 2, atr_exclude_above=5.0),
        evaluate_variant("atr_buy_veto_gt4_5_top8", frames, DEFAULT_W, 8, 2, atr_veto_above=4.5),
    ]
    baseline = variants[0]
    for variant in variants[1:]:
        variant["decision"] = _decision(variant, baseline)
    ranked = sorted(
        variants[1:],
        key=lambda v: (
            v["decision"]["beats_baseline"],
            v["metrics"]["sharpe"],
            v["beat_rate"],
            v["worst_excess"],
            v["variant"],
        ),
        reverse=True,
    )
    return {
        "experiment": "underperformance_variants",
        "n_frames": len(frames),
        "period": _frame_period(frames),
        "baseline": baseline,
        "variants": variants[1:],
        "ranked": ranked,
        "research_leader": ranked[0] if ranked else None,
        "performance_evidence_valid": False,
        "adoption_blocker": "exploratory_full-sample_comparison",
    }
