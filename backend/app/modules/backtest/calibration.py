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
from app.modules.fundamentals.repository import load_fundamentals_view
from app.modules.market_data.repository import BENCHMARK
from app.modules.pipeline.engine import load_full_panel, run_at
from app.modules.strategy.builtin import MOMENTUM_BREAKOUT

ALGO_IDS: list[str] = list(MOMENTUM_BREAKOUT.scoring_algos)
DEFAULT_W = np.array([MOMENTUM_BREAKOUT.weights[a] for a in ALGO_IDS], dtype=float)

# --- Extended scoring set (Phase-3 experiment) -------------------------------
# The 8 production scoring algos + 3 currently-observability candidates.
# vol_filter & low_risk_momentum are price-only; quality_value_momentum needs
# release-date-safe fundamentals (attached per rebalance frame, see
# precompute_frames_extended). Seed weights are small so the default-equivalent
# 8-factor allocation is barely perturbed before re-normalization.
EXTENDED_ADDED: list[str] = ["vol_filter", "low_risk_momentum", "quality_value_momentum"]
EXTENDED_IDS: list[str] = list(MOMENTUM_BREAKOUT.scoring_algos) + EXTENDED_ADDED
EXTENDED_SEED_W = 0.03  # per added factor, before re-normalization


def _extended_default_w() -> np.ndarray:
    """Production 8-factor weights with the 3 added factors at small seed weights,
    then re-normalized over all 11. This is candidate (b) in the experiment."""
    w = np.array(
        [MOMENTUM_BREAKOUT.weights[a] for a in MOMENTUM_BREAKOUT.scoring_algos]
        + [EXTENDED_SEED_W] * len(EXTENDED_ADDED),
        dtype=float,
    )
    return w / w.sum()


EXTENDED_DEFAULT_W = _extended_default_w()

# --- Value factor experiment (H1) -------------------------------------------
# Production 8 + value_composite (E/P + B/P, cross-sectional rank). value needs
# release-date-safe fundamentals (attached per frame). Seeded small before re-norm.
VALUE_ADDED: list[str] = ["value_composite"]
VALUE_IDS: list[str] = list(MOMENTUM_BREAKOUT.scoring_algos) + VALUE_ADDED


def _value_default_w() -> np.ndarray:
    w = np.array(
        [MOMENTUM_BREAKOUT.weights[a] for a in MOMENTUM_BREAKOUT.scoring_algos] + [EXTENDED_SEED_W],
        dtype=float,
    )
    return w / w.sum()


VALUE_DEFAULT_W = _value_default_w()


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


async def _precompute(
    algo_ids: list[str], years: float | None, with_fundamentals: bool
) -> list[Frame]:
    """Shared frame builder. `scores` columns follow `algo_ids` order.

    If `with_fundamentals`, attach release-date-safe fundamentals per rebalance
    (Fundamentals.release_date <= t) so fundamentals-driven algos
    (quality_value_momentum) produce point-in-time historical scores. Analyst
    data is intentionally NOT passed (snapshot-only → would be look-ahead)."""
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
        fmap = await load_fundamentals_view(t.to_pydatetime()) if with_fundamentals else None
        scored = run_at(panel, sector_of, candidates, t, fundamentals_map=fmap)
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
            rows.append([ss.scores.get(a, np.nan) for a in algo_ids])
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


async def precompute_frames(years: float | None = None) -> list[Frame]:
    """8-factor production frames (price-only; columns = ALGO_IDS)."""
    return await _precompute(ALGO_IDS, years, with_fundamentals=False)


async def precompute_frames_extended(years: float | None = None) -> list[Frame]:
    """11-factor frames (columns = EXTENDED_IDS). Attaches release-date-safe
    fundamentals per frame so quality_value_momentum scores point-in-time."""
    return await _precompute(EXTENDED_IDS, years, with_fundamentals=True)


async def precompute_frames_value(years: float | None = None) -> list[Frame]:
    """9-factor frames (columns = VALUE_IDS): production 8 + value_composite, with
    release-date-safe fundamentals so value (E/P+B/P) scores point-in-time."""
    return await _precompute(VALUE_IDS, years, with_fundamentals=True)


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    """Spearman rho = Pearson correlation on ranks."""
    if len(a) < 3:
        return 0.0
    ra = np.argsort(np.argsort(a)).astype(float)
    rb = np.argsort(np.argsort(b)).astype(float)
    ra -= ra.mean()
    rb -= rb.mean()
    denom = np.sqrt((ra**2).sum() * (rb**2).sum())
    return float((ra * rb).sum() / denom) if denom > 0 else 0.0


def factor_ic(frames: list[Frame], col: int) -> dict:
    """Per-frame Spearman IC of factor column `col` vs forward return → mean + t-stat
    (Harvey-Liu-Zhu suggest t>3 for a new factor)."""
    ics = []
    for f in frames:
        v, r = f.scores[:, col], f.fwd_ret
        m = ~np.isnan(v)
        if m.sum() >= 5:
            ics.append(_spearman(v[m], r[m]))
    arr = np.array(ics, dtype=float)
    if len(arr) == 0:
        return {"mean_ic": 0.0, "t_stat": 0.0, "n": 0}
    sd = arr.std(ddof=1) if len(arr) > 1 else 0.0
    t = float(arr.mean() / (sd / np.sqrt(len(arr)))) if sd > 0 else 0.0
    return {"mean_ic": round(float(arr.mean()), 4), "t_stat": round(t, 2), "n": len(arr)}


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
    frames: list[Frame], n_random: int = 4000, cap_weight: float = 0.35, seed: int = 7,
    default_w: np.ndarray | None = None,
) -> tuple[np.ndarray, float]:
    """Random simplex search (deterministic seed) + coordinate-ascent refine.
    Objective: TRAIN Sharpe. Caps any single weight to avoid degenerate solutions.
    `k` is inferred from the frame score matrix so this works for any factor set."""
    k = frames[0].scores.shape[1] if frames else len(ALGO_IDS)
    if default_w is None:
        default_w = DEFAULT_W
    top_n, cap = settings.backtest_top_n, settings.backtest_sector_cap
    rng = np.random.default_rng(seed)

    def norm(w):
        w = np.clip(w, 0, cap_weight)
        s = w.sum()
        return w / s if s > 0 else np.ones(k) / k

    candidates = [default_w.copy(), np.ones(k) / k]
    scales = np.array([0.3, 0.7, 1.5, 3.0])
    for _ in range(n_random):
        alpha = np.ones(k) * scales[rng.integers(len(scales))]
        candidates.append(norm(rng.dirichlet(alpha)))

    best_w = default_w.copy()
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


def _enforce_structure(w: np.ndarray, core_floor: float, cap: float, core_n: int = CORE_N) -> np.ndarray:
    w = np.clip(w, 0.0, cap)
    if w.sum() == 0:
        w = np.ones(len(w))
    w = w / w.sum()
    core = w[:core_n].sum()
    if core < core_floor:
        w[:core_n] = w[:core_n] * (core_floor / core) if core > 0 else core_floor / core_n
        sleeve = w[core_n:].sum()
        target = 1.0 - core_floor
        w[core_n:] = w[core_n:] * (target / sleeve) if sleeve > 0 else target / (len(w) - core_n)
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
    default_w: np.ndarray | None = None, core_n: int = CORE_N,
) -> tuple[np.ndarray, float]:
    """Constrained, consistency-objective optimizer: core factors keep >= core_floor,
    each weight <= cap, objective = mean per-block Sharpe (regime robustness).
    `k` is inferred from the frame score matrix so this works for any factor set."""
    k = frames[0].scores.shape[1] if frames else len(ALGO_IDS)
    if default_w is None:
        default_w = DEFAULT_W
    rng = np.random.default_rng(seed)
    scales = np.array([0.5, 1.0, 2.0])
    cands = [_enforce_structure(default_w.copy(), core_floor, cap_weight, core_n)]
    for _ in range(n_random):
        alpha = np.ones(k) * scales[rng.integers(len(scales))]
        cands.append(_enforce_structure(rng.dirichlet(alpha), core_floor, cap_weight, core_n))

    best_w = _enforce_structure(default_w.copy(), core_floor, cap_weight, core_n)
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
                w = _enforce_structure(w, core_floor, cap_weight, core_n)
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


def walk_forward(
    frames: list[Frame], folds: int = 3,
    default_w: np.ndarray | None = None, algo_ids: list[str] | None = None,
) -> list[dict]:
    """Rolling optimize→test. Each fold optimizes on data before the test block.
    `default_w`/`algo_ids` default to the 8-factor production set."""
    if default_w is None:
        default_w = DEFAULT_W
    if algo_ids is None:
        algo_ids = ALGO_IDS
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
        w, _ = optimize(train, n_random=1500, seed=11 + f, default_w=default_w)
        out.append({
            "fold": f + 1,
            "train_period": f"{train[0].date.date()}→{train[-1].date.date()}",
            "test_period": f"{test[0].date.date()}→{test[-1].date.date()}",
            "default_test": evaluate(test, default_w),
            "calibrated_test": evaluate(test, w),
            "weights": {a: round(float(x), 4) for a, x in zip(algo_ids, w, strict=True)},
        })
    return out


def weights_dict(w: np.ndarray, algo_ids: list[str] | None = None) -> dict[str, float]:
    if algo_ids is None:
        algo_ids = ALGO_IDS
    return {a: round(float(x), 4) for a, x in zip(algo_ids, w, strict=True)}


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
        experiment="8factor",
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


async def run_calibration_extended() -> dict:
    """Phase-3 experiment: does adding vol_filter, low_risk_momentum, and
    quality_value_momentum to the production scoring set improve OOS performance
    after weight calibration?

    Compares four things out-of-sample (TEST):
      (a) production 8-factor default        (8-factor frames)
      (b) 11-factor seed (3 added small + renorm)
      (c) 11-factor free-optimized
      (d) 11-factor robust-constrained
    Adopt the 11-factor config ONLY IF a calibrated 11-factor variant beats the
    8-factor default on TEST Sharpe by >= SHARPE_MARGIN (anti-overfit discipline).
    """
    await init_db()
    # 8-factor frames (price-only) for the production baseline.
    base_frames = await precompute_frames()
    # 11-factor frames with release-date-safe fundamentals for the candidates.
    ext_frames = await precompute_frames_extended()

    base_train, base_test = split(base_frames, 0.6)
    ext_train, ext_test = split(ext_frames, 0.6)

    # 11-factor optimized variants (k inferred from frames; seeded from EXTENDED_DEFAULT_W).
    w_free, _ = optimize(ext_train, default_w=EXTENDED_DEFAULT_W)
    w_robust, _ = optimize_robust(ext_train, default_w=EXTENDED_DEFAULT_W)

    # (a) baseline lives on 8-factor frames; (b)-(d) live on 11-factor frames.
    base_eval = {"train": evaluate(base_train, DEFAULT_W), "test": evaluate(base_test, DEFAULT_W)}
    ext_candidates = {
        "ext_seed": EXTENDED_DEFAULT_W,
        "ext_free": w_free,
        "ext_robust": w_robust,
    }
    train_metrics = {"default_8f": base_eval["train"]}
    test_metrics = {"default_8f": base_eval["test"]}
    for name, w in ext_candidates.items():
        train_metrics[name] = evaluate(ext_train, w)
        test_metrics[name] = evaluate(ext_test, w)

    # Decision: does any 11-factor variant beat the 8-factor default on TEST Sharpe
    # by the adoption margin?
    base_test_sharpe = test_metrics["default_8f"]["sharpe"]
    ranked_ext = sorted(ext_candidates, key=lambda n: -test_metrics[n]["sharpe"])
    best_ext = ranked_ext[0]
    best_ext_sharpe = test_metrics[best_ext]["sharpe"]
    adopt = best_ext_sharpe >= base_test_sharpe + SHARPE_MARGIN
    chosen = best_ext if adopt else "default_8f"

    weights_out = {"default_8f": weights_dict(DEFAULT_W)}
    for name, w in ext_candidates.items():
        weights_out[name] = weights_dict(w, EXTENDED_IDS)

    result = {
        "experiment": "11factor",
        "added_factors": EXTENDED_ADDED,
        "n_frames_8f": len(base_frames),
        "n_frames_11f": len(ext_frames),
        "full_period": f"{ext_frames[0].date.date()}→{ext_frames[-1].date.date()}",
        "train_period": f"{ext_train[0].date.date()}→{ext_train[-1].date.date()}",
        "test_period": f"{ext_test[0].date.date()}→{ext_test[-1].date.date()}",
        "weights": weights_out,
        "train_metrics": train_metrics,
        "test_metrics": test_metrics,
        "walk_forward": walk_forward(
            ext_frames, folds=3, default_w=EXTENDED_DEFAULT_W, algo_ids=EXTENDED_IDS
        ),
        "decision": {
            "chosen": chosen,
            "adopt_11factor": adopt,
            "best_11factor_variant": best_ext,
            "chosen_weights": weights_out[chosen],
            "rationale": (
                f"best 11-factor variant '{best_ext}' OOS Sharpe ({best_ext_sharpe:.2f}) "
                f"{'beats' if adopt else 'does NOT beat'} 8-factor default "
                f"({base_test_sharpe:.2f}) by margin {SHARPE_MARGIN} → keep {chosen}"
            ),
        },
    }

    from datetime import datetime

    from app.modules.backtest.models import CalibrationRun

    await CalibrationRun(
        created_at=datetime.now(UTC),
        experiment="11factor",
        full_period=result["full_period"],
        train_period=result["train_period"],
        test_period=result["test_period"],
        n_frames=result["n_frames_11f"],
        weights=result["weights"],
        train_metrics=result["train_metrics"],
        test_metrics=result["test_metrics"],
        walk_forward=result["walk_forward"],
        decision=result["decision"],
    ).insert()
    return result


async def run_calibration_value() -> dict:
    """H1: does adding a value factor (E/P + B/P, cross-sectional rank) to the
    8-factor scoring set improve OOS? Compares the 8-factor default vs 9-factor
    seed/free/robust on TEST Sharpe; adopt the value variant ONLY if it beats the
    default by >= SHARPE_MARGIN (anti-overfit). Also reports the value factor's
    standalone IC (Spearman score vs forward return) + t-stat."""
    await init_db()
    base_frames = await precompute_frames()
    val_frames = await precompute_frames_value()
    base_train, base_test = split(base_frames, 0.6)
    val_train, val_test = split(val_frames, 0.6)

    w_free, _ = optimize(val_train, default_w=VALUE_DEFAULT_W)
    w_robust, _ = optimize_robust(val_train, default_w=VALUE_DEFAULT_W)

    base_eval = {"train": evaluate(base_train, DEFAULT_W), "test": evaluate(base_test, DEFAULT_W)}
    val_candidates = {"val_seed": VALUE_DEFAULT_W, "val_free": w_free, "val_robust": w_robust}
    train_metrics = {"default_8f": base_eval["train"]}
    test_metrics = {"default_8f": base_eval["test"]}
    for name, w in val_candidates.items():
        train_metrics[name] = evaluate(val_train, w)
        test_metrics[name] = evaluate(val_test, w)

    base_test_sharpe = test_metrics["default_8f"]["sharpe"]
    ranked = sorted(val_candidates, key=lambda n: -test_metrics[n]["sharpe"])
    best = ranked[0]
    best_s = test_metrics[best]["sharpe"]
    adopt = best_s >= base_test_sharpe + SHARPE_MARGIN
    chosen = best if adopt else "default_8f"

    weights_out = {"default_8f": weights_dict(DEFAULT_W)}
    for name, w in val_candidates.items():
        weights_out[name] = weights_dict(w, VALUE_IDS)

    value_col = VALUE_IDS.index("value_composite")
    ic_full = factor_ic(val_frames, value_col)
    ic_test = factor_ic(val_test, value_col)

    result = {
        "experiment": "9factor_value",
        "added_factors": VALUE_ADDED,
        "n_frames_8f": len(base_frames),
        "n_frames_9f": len(val_frames),
        "full_period": f"{val_frames[0].date.date()}→{val_frames[-1].date.date()}",
        "train_period": f"{val_train[0].date.date()}→{val_train[-1].date.date()}",
        "test_period": f"{val_test[0].date.date()}→{val_test[-1].date.date()}",
        "weights": weights_out,
        "train_metrics": train_metrics,
        "test_metrics": test_metrics,
        "value_ic": {"full": ic_full, "test": ic_test},
        "walk_forward": walk_forward(val_frames, folds=3, default_w=VALUE_DEFAULT_W, algo_ids=VALUE_IDS),
        "decision": {
            "chosen": chosen,
            "adopt_value": adopt,
            "best_variant": best,
            "chosen_weights": weights_out[chosen],
            "rationale": (
                f"best value variant '{best}' OOS Sharpe ({best_s:.2f}) "
                f"{'beats' if adopt else 'does NOT beat'} 8-factor default "
                f"({base_test_sharpe:.2f}) by margin {SHARPE_MARGIN} → keep {chosen}. "
                f"value IC(full)={ic_full['mean_ic']} t={ic_full['t_stat']}"
            ),
        },
    }

    from datetime import datetime

    from app.modules.backtest.models import CalibrationRun

    await CalibrationRun(
        created_at=datetime.now(UTC),
        experiment="9factor_value",
        full_period=result["full_period"],
        train_period=result["train_period"],
        test_period=result["test_period"],
        n_frames=result["n_frames_9f"],
        weights=result["weights"],
        train_metrics=result["train_metrics"],
        test_metrics=result["test_metrics"],
        walk_forward=result["walk_forward"],
        decision=result["decision"],
    ).insert()
    return result
