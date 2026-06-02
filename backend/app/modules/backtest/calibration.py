"""Weight calibration — look-ahead-safe, fast, deterministic.

Key idea: per-symbol *raw* algo scores do NOT depend on the weights — only the
combination does. So we precompute, once per rebalance, the score matrix +
veto inputs + realized forward return, then evaluate thousands of candidate
weight vectors in milliseconds (combine -> veto -> label -> sector-aware top-N
-> portfolio return). This turns hours of backtesting into seconds.

Methodology: optimize on a TRAIN slice, validate on a held-out TEST slice and
via walk-forward folds. Adopt calibrated weights ONLY if they hold up
out-of-sample (anti-overfitting).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC

import numpy as np
import pandas as pd

from app.core.config import settings
from app.core.db import init_db
from app.modules.backtest.engine import _price_at, _rebalance_dates
from app.modules.backtest.metrics import beta_alpha, metrics_from_monthly
from app.modules.market_data.repository import BENCHMARK
from app.modules.pipeline.engine import load_full_panel, run_at
from app.modules.strategy.builtin import MOMENTUM_BREAKOUT

ALGO_IDS: list[str] = list(MOMENTUM_BREAKOUT.scoring_algos)
DEFAULT_W = np.array([MOMENTUM_BREAKOUT.weights[a] for a in ALGO_IDS], dtype=float)


@dataclass(slots=True)
class Frame:
    date: pd.Timestamp
    regime: str
    scores: np.ndarray  # [n_symbols, n_algos], NaN where the algo gave no score
    atr_pct: np.ndarray  # [n_symbols]
    sector_codes: np.ndarray  # [n_symbols] int
    symbol_codes: np.ndarray  # [n_symbols] int (alphabetical → deterministic tie-break)
    fwd_ret: np.ndarray  # [n_symbols] realized t->t_next, net of round-trip cost
    bench_ret: float


async def precompute_frames(years: float | None = None) -> list[Frame]:
    panel, sector_of, candidates = await load_full_panel()
    bench = panel[BENCHMARK]
    end = bench.index.max()
    # Use the maximum usable history (factors need ~14 months lookback).
    start = bench.index.min() + pd.DateOffset(months=15)
    if years:
        start = max(start, end - pd.DateOffset(years=years))
    rebal = _rebalance_dates(bench.index, start, end)
    cost = 2 * settings.backtest_slippage_bps / 10_000.0

    frames: list[Frame] = []
    for i in range(len(rebal) - 1):
        t, t_next = rebal[i], rebal[i + 1]
        scored = run_at(panel, sector_of, candidates, t)
        if not scored:
            continue
        regime = scored[0].regime or "UNKNOWN"
        rows, atr, secs, syms, fwd = [], [], [], [], []
        for ss in scored:
            df = panel.get(ss.symbol)
            entry = _price_at(df, t) if df is not None else None
            exit_ = _price_at(df, t_next) if df is not None else None
            if not (entry and exit_ and entry > 0):
                continue
            rows.append([ss.scores.get(a, np.nan) for a in ALGO_IDS])
            atr.append(ss.features.get("atr_pct", np.nan))
            secs.append(ss.sector or "?")
            syms.append(ss.symbol)
            fwd.append(exit_ / entry - 1.0 - cost)
        if not syms:
            continue
        sec_codes = np.unique(secs, return_inverse=True)[1]
        sym_codes = np.argsort(np.argsort(np.array(syms)))  # rank → alphabetical tie-break
        b_e, b_x = _price_at(bench, t), _price_at(bench, t_next)
        b_ret = (b_x / b_e - 1.0) if b_e and b_x else 0.0
        frames.append(
            Frame(
                date=t, regime=regime, scores=np.array(rows, dtype=float),
                atr_pct=np.array(atr, dtype=float), sector_codes=sec_codes,
                symbol_codes=sym_codes, fwd_ret=np.array(fwd, dtype=float), bench_ret=b_ret,
            )
        )
    return frames


def _period_returns(frames: list[Frame], w: np.ndarray, top_n: int, cap: int) -> tuple[list[float], list[float]]:
    denom = w.sum()
    buy_thr = settings.label_buy
    port, bench = [], []
    for f in frames:
        Sf = np.where(np.isnan(f.scores), 0.0, f.scores)
        combined = (Sf * w).sum(axis=1) / denom
        # veto ladder (identical to runner.py)
        capv = np.full(combined.shape, 100.0)
        if f.regime == "PANIC":
            capv = np.minimum(capv, settings.veto_panic_cap)
        if f.regime == "BEAR":
            capv = np.minimum(capv, settings.veto_bear_cap)
        hv = (~np.isnan(f.atr_pct)) & (f.atr_pct > settings.high_vol_atr_pct)
        capv = np.where(hv, np.minimum(capv, settings.veto_high_vol_cap), capv)
        combined = np.minimum(combined, capv)
        # deterministic order: -combined, then symbol (alphabetical)
        order = np.lexsort((f.symbol_codes, -combined))
        # sector-aware top-N among buyable (combined >= BUY threshold)
        picks: list[int] = []
        per_sector: dict[int, int] = {}
        for idx in order:
            if combined[idx] < buy_thr:
                break  # order is desc by combined → rest are below too
            sc = int(f.sector_codes[idx])
            if per_sector.get(sc, 0) >= cap:
                continue
            picks.append(idx)
            per_sector[sc] = per_sector.get(sc, 0) + 1
            if len(picks) >= top_n:
                break
        ret = float(f.fwd_ret[picks].mean()) if picks else 0.0
        port.append(ret)
        bench.append(f.bench_ret)
    return port, bench


def _years(frames: list[Frame]) -> float:
    if len(frames) < 2:
        return max(len(frames) / 12.0, 1e-6)
    return max((frames[-1].date - frames[0].date).days / 365.25, 1e-6)


def evaluate(frames: list[Frame], w: np.ndarray, top_n: int | None = None, cap: int | None = None) -> dict:
    top_n = top_n or settings.backtest_top_n
    cap = cap or settings.backtest_sector_cap
    port, bench = _period_returns(frames, w, top_n, cap)
    yrs = _years(frames)
    m = metrics_from_monthly(port, yrs)
    bm = metrics_from_monthly(bench, yrs)
    m.update(beta_alpha(port, bench))
    m["excess_cagr"] = round(m["cagr"] - bm["cagr"], 4)
    return m


def _sharpe(frames: list[Frame], w: np.ndarray, top_n: int, cap: int) -> float:
    port, _ = _period_returns(frames, w, top_n, cap)
    a = np.asarray(port)
    sd = a.std(ddof=1) if len(a) > 1 else 0.0
    return float(a.mean() / sd * np.sqrt(12)) if sd > 0 else 0.0


def optimize(
    frames: list[Frame], n_random: int = 4000, cap_weight: float = 0.35, seed: int = 7
) -> tuple[np.ndarray, float]:
    """Random simplex search (deterministic seed) + coordinate-ascent refine.
    Objective: TRAIN Sharpe. Caps any single weight to avoid degenerate solutions."""
    k = len(ALGO_IDS)
    top_n, cap = settings.backtest_top_n, settings.backtest_sector_cap
    rng = np.random.default_rng(seed)

    def norm(w):
        w = np.clip(w, 0, cap_weight)
        s = w.sum()
        return w / s if s > 0 else np.ones(k) / k

    candidates = [DEFAULT_W.copy(), np.ones(k) / k]
    scales = np.array([0.3, 0.7, 1.5, 3.0])
    for _ in range(n_random):
        alpha = np.ones(k) * scales[rng.integers(len(scales))]
        candidates.append(norm(rng.dirichlet(alpha)))

    best_w = DEFAULT_W.copy()
    best_s = _sharpe(frames, best_w, top_n, cap)
    for w in candidates:
        s = _sharpe(frames, w, top_n, cap)
        if s > best_s:
            best_s, best_w = s, w

    # coordinate ascent: shift weight between factor pairs
    step = 0.04
    for _ in range(60):
        improved = False
        for i in range(k):
            for j in range(k):
                if i == j:
                    continue
                w = best_w.copy()
                w[i] += step
                w[j] -= step
                if w[j] < 0:
                    continue
                w = norm(w)
                s = _sharpe(frames, w, top_n, cap)
                if s > best_s + 1e-9:
                    best_s, best_w, improved = s, w, True
        if not improved:
            step /= 2
            if step < 0.005:
                break
    return best_w, best_s


CORE_N = 4  # first 4 ids are the core (momentum_12_1, trend_leaders, fifty_two_week, sector_rotation_short)


def _enforce_structure(w: np.ndarray, core_floor: float, cap: float) -> np.ndarray:
    w = np.clip(w, 0.0, cap)
    if w.sum() == 0:
        w = np.ones(len(w))
    w = w / w.sum()
    core = w[:CORE_N].sum()
    if core < core_floor:
        w[:CORE_N] = w[:CORE_N] * (core_floor / core) if core > 0 else core_floor / CORE_N
        sleeve = w[CORE_N:].sum()
        target = 1.0 - core_floor
        w[CORE_N:] = w[CORE_N:] * (target / sleeve) if sleeve > 0 else target / (len(w) - CORE_N)
    return w / w.sum()


def _consistency_sharpe(frames: list[Frame], w: np.ndarray, blocks: int = 4) -> float:
    """Mean of per-block Sharpe — rewards weights that work across regimes, not one window."""
    top_n, cap = settings.backtest_top_n, settings.backtest_sector_cap
    n = len(frames)
    if n < blocks * 3:
        return _sharpe(frames, w, top_n, cap)
    size = n // blocks
    sharpes = []
    for b in range(blocks):
        chunk = frames[b * size : (b + 1) * size] if b < blocks - 1 else frames[b * size :]
        sharpes.append(_sharpe(chunk, w, top_n, cap))
    return float(np.mean(sharpes))


def optimize_robust(
    frames: list[Frame], core_floor: float = 0.55, cap_weight: float = 0.30,
    n_random: int = 4000, seed: int = 23,
) -> tuple[np.ndarray, float]:
    """Constrained, consistency-objective optimizer: core factors keep >= core_floor,
    each weight <= cap, objective = mean per-block Sharpe (regime robustness)."""
    k = len(ALGO_IDS)
    rng = np.random.default_rng(seed)
    scales = np.array([0.5, 1.0, 2.0])
    cands = [_enforce_structure(DEFAULT_W.copy(), core_floor, cap_weight)]
    for _ in range(n_random):
        alpha = np.ones(k) * scales[rng.integers(len(scales))]
        cands.append(_enforce_structure(rng.dirichlet(alpha), core_floor, cap_weight))

    best_w = _enforce_structure(DEFAULT_W.copy(), core_floor, cap_weight)
    best_s = _consistency_sharpe(frames, best_w)
    for w in cands:
        s = _consistency_sharpe(frames, w)
        if s > best_s:
            best_s, best_w = s, w

    step = 0.04
    for _ in range(50):
        improved = False
        for i in range(k):
            for j in range(k):
                if i == j:
                    continue
                w = best_w.copy()
                w[i] += step
                w[j] -= step
                if w[j] < 0:
                    continue
                w = _enforce_structure(w, core_floor, cap_weight)
                s = _consistency_sharpe(frames, w)
                if s > best_s + 1e-9:
                    best_s, best_w, improved = s, w, True
        if not improved:
            step /= 2
            if step < 0.005:
                break
    return best_w, best_s


def shrink(w_opt: np.ndarray, alpha: float) -> np.ndarray:
    """Blend toward the literature prior (default). alpha=0 → default, 1 → w_opt."""
    w = (1 - alpha) * DEFAULT_W + alpha * w_opt
    return w / w.sum()


def split(frames: list[Frame], train_frac: float = 0.6) -> tuple[list[Frame], list[Frame]]:
    n = int(len(frames) * train_frac)
    return frames[:n], frames[n:]


def walk_forward(frames: list[Frame], folds: int = 3) -> list[dict]:
    """Rolling optimize→test. Each fold optimizes on data before the test block."""
    out = []
    n = len(frames)
    test_size = n // (folds + 1)
    for f in range(folds):
        train_end = test_size * (f + 1)
        test_start, test_end = train_end, train_end + test_size
        train = frames[:train_end]
        test = frames[test_start:test_end]
        if len(train) < 6 or len(test) < 3:
            continue
        w, _ = optimize(train, n_random=1500, seed=11 + f)
        out.append({
            "fold": f + 1,
            "train_period": f"{train[0].date.date()}→{train[-1].date.date()}",
            "test_period": f"{test[0].date.date()}→{test[-1].date.date()}",
            "default_test": evaluate(test, DEFAULT_W),
            "calibrated_test": evaluate(test, w),
            "weights": {a: round(float(x), 4) for a, x in zip(ALGO_IDS, w, strict=True)},
        })
    return out


def weights_dict(w: np.ndarray) -> dict[str, float]:
    return {a: round(float(x), 4) for a, x in zip(ALGO_IDS, w, strict=True)}


SHARPE_MARGIN = 0.10  # adopt non-default only if it beats default test Sharpe by this


async def run_calibration() -> dict:
    await init_db()
    frames = await precompute_frames()
    train, test = split(frames, 0.6)

    w_free, _ = optimize(train)  # unconstrained — expected to overfit
    w_robust, _ = optimize_robust(train)  # constrained + consistency objective

    candidates = {
        "default": DEFAULT_W,
        "free": w_free,
        "robust": w_robust,
        "robust_shrunk_0.5": shrink(w_robust, 0.5),
    }
    train_metrics = {k: evaluate(train, w) for k, w in candidates.items()}
    test_metrics = {k: evaluate(test, w) for k, w in candidates.items()}

    # Decision: pick best TEST Sharpe; adopt over default only with a margin.
    default_test_sharpe = test_metrics["default"]["sharpe"]
    ranked = sorted(test_metrics.items(), key=lambda kv: -kv[1]["sharpe"])
    best_name, best_m = ranked[0]
    adopt = best_name != "default" and best_m["sharpe"] >= default_test_sharpe + SHARPE_MARGIN
    chosen_name = best_name if adopt else "default"
    chosen_w = candidates[chosen_name]

    result = {
        "n_frames": len(frames),
        "full_period": f"{frames[0].date.date()}→{frames[-1].date.date()}",
        "train_period": f"{train[0].date.date()}→{train[-1].date.date()}",
        "test_period": f"{test[0].date.date()}→{test[-1].date.date()}",
        "weights": {k: weights_dict(w) for k, w in candidates.items()},
        "train_metrics": train_metrics,
        "test_metrics": test_metrics,
        "walk_forward": walk_forward(frames, folds=3),
        "decision": {
            "chosen": chosen_name,
            "adopt_calibrated": adopt,
            "chosen_weights": weights_dict(chosen_w),
            "rationale": (
                f"{best_name} best OOS Sharpe ({best_m['sharpe']:.2f}) "
                f"{'beats' if adopt else 'does NOT beat'} default ({default_test_sharpe:.2f}) "
                f"by margin {SHARPE_MARGIN} → keep {chosen_name}"
            ),
        },
    }

    from datetime import datetime

    from app.modules.backtest.models import CalibrationRun

    await CalibrationRun(
        created_at=datetime.now(UTC),
        full_period=result["full_period"],
        train_period=result["train_period"],
        test_period=result["test_period"],
        n_frames=result["n_frames"],
        weights=result["weights"],
        train_metrics=result["train_metrics"],
        test_metrics=result["test_metrics"],
        walk_forward=result["walk_forward"],
        decision=result["decision"],
    ).insert()
    return result
