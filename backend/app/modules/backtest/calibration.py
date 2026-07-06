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

import math
from dataclasses import dataclass
from datetime import UTC

import numpy as np
import pandas as pd

from app.core.config import settings
from app.core.db import init_db
from app.modules.backtest.engine import _next_trading_day, _price_at, _rebalance_dates
from app.modules.backtest.metrics import beta_alpha, metrics_from_monthly
from app.modules.fundamentals.repository import load_fundamentals_view
from app.modules.market_data.repository import BENCHMARK
from app.modules.pipeline.engine import load_full_panel, run_at
from app.modules.strategy.builtin import MOMENTUM_BREAKOUT
from app.modules.strategy.risk_adjustments import apply_atr_score_penalties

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

# --- Factor-engineering experiment (H4 gross-profitability + H5 low-vol) -----
FACTOR_ADDED: list[str] = ["gross_profitability", "low_volatility"]
FACTOR_IDS: list[str] = list(MOMENTUM_BREAKOUT.scoring_algos) + FACTOR_ADDED


def _factor_default_w() -> np.ndarray:
    w = np.array(
        [MOMENTUM_BREAKOUT.weights[a] for a in MOMENTUM_BREAKOUT.scoring_algos]
        + [EXTENDED_SEED_W] * len(FACTOR_ADDED),
        dtype=float,
    )
    return w / w.sum()


FACTOR_DEFAULT_W = _factor_default_w()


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
    symbols: tuple[str, ...] = ()  # global symbol identity (turnover/hysteresis, H7)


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
        # t+1 execution — same convention as engine.py: the signal needs
        # day-t's close, so fwd_ret (the calibration label) must be measured
        # from the NEXT trading day's close. Filling at t inflates momentum
        # labels via the overnight drift and biases every adoption gate.
        d_enter = _next_trading_day(bench.index, t) or t
        d_exit = _next_trading_day(bench.index, t_next) or t_next
        fmap = await load_fundamentals_view(t.to_pydatetime()) if with_fundamentals else None
        scored = run_at(panel, sector_of, candidates, t, fundamentals_map=fmap)
        if not scored:
            continue
        regime = scored[0].regime or "UNKNOWN"
        rows, atr, secs, syms, fwd = [], [], [], [], []
        for ss in scored:
            df = panel.get(ss.symbol)
            entry = _price_at(df, d_enter) if df is not None else None
            exit_ = _price_at(df, d_exit) if df is not None else None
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
        b_e, b_x = _price_at(bench, d_enter), _price_at(bench, d_exit)
        b_ret = (b_x / b_e - 1.0) if b_e and b_x else 0.0
        frames.append(
            Frame(
                date=t, regime=regime, scores=np.array(rows, dtype=float),
                atr_pct=np.array(atr, dtype=float), sector_codes=sec_codes,
                symbol_codes=sym_codes, fwd_ret=np.array(fwd, dtype=float), bench_ret=b_ret,
                symbols=tuple(syms),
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


# --- H9: validation rigor — Probabilistic & Deflated Sharpe (Bailey-LdP) -----
_EULER = 0.5772156649015329  # Euler-Mascheroni


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_ppf(p: float) -> float:
    """Inverse standard-normal CDF (Acklam rational approximation, |err|<1.2e-9)."""
    if p <= 0.0:
        return -math.inf
    if p >= 1.0:
        return math.inf
    a = [-3.969683028665376e1, 2.209460984245205e2, -2.759285104469687e2,
         1.383577518672690e2, -3.066479806614716e1, 2.506628277459239e0]
    b = [-5.447609879822406e1, 1.615858368580409e2, -1.556989798598866e2,
         6.680131188771972e1, -1.328068155288572e1]
    c = [-7.784894002430293e-3, -3.223964580411365e-1, -2.400758277161838e0,
         -2.549732539343734e0, 4.374664141464968e0, 2.938163982698783e0]
    d = [7.784695709041462e-3, 3.224671290700398e-1, 2.445134137142996e0,
         3.754408661907416e0]
    plow, phigh = 0.02425, 1 - 0.02425
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    if p <= phigh:
        q = p - 0.5
        r = q * q
        return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)
    q = math.sqrt(-2 * math.log(1 - p))
    return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)


def _sharpe_moments(returns: list[float]) -> tuple[float, int, float, float]:
    """Per-period (non-annualized) Sharpe, n, skew, kurtosis (non-excess; normal=3)."""
    a = np.asarray(returns, dtype=float)
    n = len(a)
    if n < 2:
        return 0.0, n, 0.0, 3.0
    mu, sd = a.mean(), a.std(ddof=1)
    if sd == 0:
        return 0.0, n, 0.0, 3.0
    z = (a - mu) / sd  # same (ddof=1) scale as the Sharpe → consistent skew/kurt for PSR/DSR
    return float(mu / sd), n, float((z**3).mean()), float((z**4).mean())


def probabilistic_sharpe(sr: float, n: int, skew: float, kurt: float, sr_ref: float = 0.0) -> float:
    """P(true per-period Sharpe > sr_ref) given observed sr, n, skew, kurt."""
    if n < 2:
        return 0.0
    denom = math.sqrt(max(1e-12, 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr))
    return _norm_cdf((sr - sr_ref) * math.sqrt(n - 1) / denom)


def deflated_sharpe(sr: float, n: int, skew: float, kurt: float, n_trials: int, sr_var: float) -> float:
    """DSR: PSR against the expected MAX Sharpe of N independent zero-skill trials
    (penalizes selecting the best of many weight candidates)."""
    if n_trials < 2 or sr_var <= 0:
        return probabilistic_sharpe(sr, n, skew, kurt, 0.0)
    sd_sr = math.sqrt(sr_var)
    sr_star = sd_sr * (
        (1 - _EULER) * _norm_ppf(1 - 1.0 / n_trials)
        + _EULER * _norm_ppf(1 - 1.0 / (n_trials * math.e))
    )
    return probabilistic_sharpe(sr, n, skew, kurt, sr_star)


DSR_MIN = 0.90  # adopt a searched variant only if its OOS Deflated Sharpe clears this


def _adoption_dsr(test_frames: list[Frame], w: np.ndarray, trials_annual: np.ndarray) -> dict:
    """PSR + DSR for weight `w` on its TEST returns, deflated by the search breadth
    (`trials_annual` = annualized Sharpes optimize evaluated; converted to per-period)."""
    port, _ = _period_returns(test_frames, w, settings.backtest_top_n, settings.backtest_sector_cap)
    sr, n, skew, kurt = _sharpe_moments(port)
    trials_pp = np.asarray(trials_annual, dtype=float) / np.sqrt(12.0)
    n_trials = int(len(trials_pp))
    sr_var = float(trials_pp.var(ddof=1)) if n_trials > 1 else 0.0
    return {
        "per_period_sharpe": round(sr, 4), "n": n, "skew": round(skew, 3),
        "kurtosis": round(kurt, 3), "n_trials": n_trials,
        "psr": round(probabilistic_sharpe(sr, n, skew, kurt, 0.0), 4),
        "dsr": round(deflated_sharpe(sr, n, skew, kurt, n_trials, sr_var), 4),
    }


def _transform_cols(frames: list[Frame], cols: list[int], mode: str) -> list[Frame]:
    """New frames with the given score COLUMNS transformed cross-sectionally per frame
    (production untouched): mode='rank' → percentile [0,100] (deterministic
    (value,symbol) tie-break, H2); mode='zscore' → winsorized [1,99]-pct z mapped to
    [0,100] (H3). NaN cells stay NaN (missing_as_zero unchanged)."""
    out: list[Frame] = []
    for f in frames:
        S = f.scores.copy()
        for c in cols:
            idx = np.where(~np.isnan(S[:, c]))[0]
            if len(idx) < 3:
                continue
            v = S[idx, c]
            if mode == "rank":
                order = np.lexsort((f.symbol_codes[idx], v))  # (value, symbol) tie-break
                ranks = np.empty(len(idx))
                ranks[order] = np.arange(len(idx))
                S[idx, c] = 100.0 * ranks / (len(idx) - 1)
            elif mode == "zscore":
                lo, hi = np.percentile(v, 1), np.percentile(v, 99)
                w = np.clip(v, lo, hi)
                sd = w.std(ddof=1)
                z = (w - w.mean()) / sd if sd > 0 else np.zeros(len(w))
                S[idx, c] = np.clip(50.0 + z * 20.0, 0.0, 100.0)
        out.append(Frame(
            date=f.date, regime=f.regime, scores=S, atr_pct=f.atr_pct,
            sector_codes=f.sector_codes, symbol_codes=f.symbol_codes,
            fwd_ret=f.fwd_ret, bench_ret=f.bench_ret, symbols=f.symbols,
        ))
    return out


def _sector_neutral_rank(frames: list[Frame], col: int) -> list[Frame]:
    """Re-rank score column `col` WITHIN each sector (sector-neutral momentum, H8).
    Sectors with <3 names keep their existing (universe) value."""
    out: list[Frame] = []
    for f in frames:
        S = f.scores.copy()
        for sc in np.unique(f.sector_codes):
            idx = np.where((f.sector_codes == sc) & ~np.isnan(S[:, col]))[0]
            if len(idx) < 3:
                continue
            v = S[idx, col]
            order = np.lexsort((f.symbol_codes[idx], v))
            ranks = np.empty(len(idx))
            ranks[order] = np.arange(len(idx))
            S[idx, col] = 100.0 * ranks / (len(idx) - 1)
        out.append(Frame(
            date=f.date, regime=f.regime, scores=S, atr_pct=f.atr_pct,
            sector_codes=f.sector_codes, symbol_codes=f.symbol_codes,
            fwd_ret=f.fwd_ret, bench_ret=f.bench_ret, symbols=f.symbols,
        ))
    return out


def _returns_with_turnover(
    frames: list[Frame], w: np.ndarray, top_n: int, cap: int, sell_band: float | None = None
) -> tuple[list[float], float]:
    """Like _period_returns but turnover-aware (H7): charges round-trip cost ONLY on
    NEWLY-bought names (held names aren't re-traded), and optionally applies HYSTERESIS —
    re-hold a prior name while its combined >= sell_band (a no-trade band below the BUY
    threshold). Returns (port_returns, avg_turnover). Needs frame.symbols."""
    denom = w.sum()
    buy_thr = settings.label_buy
    cost = 2 * settings.backtest_slippage_bps / 10_000.0
    port: list[float] = []
    turnovers: list[float] = []
    prev: set[str] = set()
    for f in frames:
        Sf = np.where(np.isnan(f.scores), 0.0, f.scores)
        combined = (Sf * w).sum(axis=1) / denom
        combined = apply_atr_score_penalties(combined, f.atr_pct)
        capv = np.full(combined.shape, 100.0)
        if f.regime == "PANIC":
            capv = np.minimum(capv, settings.veto_panic_cap)
        if f.regime == "BEAR":
            capv = np.minimum(capv, settings.veto_bear_cap)
        hv = (~np.isnan(f.atr_pct)) & (f.atr_pct > settings.high_vol_atr_pct)
        capv = np.where(hv, np.minimum(capv, settings.veto_high_vol_cap), capv)
        combined = np.minimum(combined, capv)
        order = np.lexsort((f.symbol_codes, -combined))
        sym = f.symbols
        gross = f.fwd_ret + cost  # recover pre-cost return (cost was baked per name)
        picks: list[int] = []
        per_sector: dict[int, int] = {}
        if sell_band is not None and sym:  # hysteresis: re-hold prior names above band
            sidx = {s: i for i, s in enumerate(sym)}
            for s in prev:
                i = sidx.get(s)
                if i is None or combined[i] < sell_band:
                    continue
                scd = int(f.sector_codes[i])
                if per_sector.get(scd, 0) >= cap or len(picks) >= top_n:
                    continue
                picks.append(i)
                per_sector[scd] = per_sector.get(scd, 0) + 1
        held = set(picks)
        for idx in order:
            if len(picks) >= top_n or combined[idx] < buy_thr:
                break
            if idx in held:
                continue
            scd = int(f.sector_codes[idx])
            if per_sector.get(scd, 0) >= cap:
                continue
            picks.append(idx)
            per_sector[scd] = per_sector.get(scd, 0) + 1
        if picks:
            rets = [gross[i] - (0.0 if (sym and sym[i] in prev) else cost) for i in picks]
            port.append(float(np.mean(rets)))
        else:
            port.append(0.0)
        cur = {sym[i] for i in picks} if sym else set()
        if prev and cur:
            turnovers.append(len(cur - prev) / len(cur))
        prev = cur
    return port, (float(np.mean(turnovers)) if turnovers else 0.0)


def _oos_gate(base_sr: float, test_frames: list[Frame], w: np.ndarray, trials: np.ndarray | None = None) -> dict:
    """OOS double gate vs an 8-factor baseline Sharpe: margin>=SHARPE_MARGIN AND DSR>=DSR_MIN."""
    m = evaluate(test_frames, w)
    port, _ = _period_returns(test_frames, w, settings.backtest_top_n, settings.backtest_sector_cap)
    sr, n, sk, ku = _sharpe_moments(port)
    psr = probabilistic_sharpe(sr, n, sk, ku, 0.0)
    if trials is not None and len(trials) > 1:
        tr = np.asarray(trials, dtype=float) / np.sqrt(12.0)
        dsr = deflated_sharpe(sr, n, sk, ku, len(tr), float(tr.var(ddof=1)))
    else:
        dsr = psr
    margin_ok = m["sharpe"] >= base_sr + SHARPE_MARGIN
    return {"oos_sharpe": round(m["sharpe"], 3), "margin_ok": margin_ok,
            "psr": round(psr, 4), "dsr": round(dsr, 4), "adopt": margin_ok and dsr >= DSR_MIN}


def _period_returns(frames: list[Frame], w: np.ndarray, top_n: int, cap: int) -> tuple[list[float], list[float]]:
    denom = w.sum()
    buy_thr = settings.label_buy
    port, bench = [], []
    for f in frames:
        Sf = np.where(np.isnan(f.scores), 0.0, f.scores)
        combined = (Sf * w).sum(axis=1) / denom
        combined = apply_atr_score_penalties(combined, f.atr_pct)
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
) -> tuple[np.ndarray, float, np.ndarray]:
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

    trials: list[float] = []
    best_w = default_w.copy()
    best_s = _sharpe(frames, best_w, top_n, cap)
    trials.append(best_s)
    for w in candidates:
        s = _sharpe(frames, w, top_n, cap)
        trials.append(s)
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
                trials.append(s)
                if s > best_s + 1e-9:
                    best_s, best_w, improved = s, w, True
        if not improved:
            step /= 2
            if step < 0.005:
                break
    return best_w, best_s, np.array(trials, dtype=float)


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


def split(frames: list[Frame], train_frac: float = 0.6, embargo: int = 0) -> tuple[list[Frame], list[Frame]]:
    """Chronological split. `embargo` drops that many frames at the boundary so the
    train's last forward-return label (one rebalance horizon) can't leak into test."""
    n = int(len(frames) * train_frac)
    return frames[:n], frames[n + embargo:]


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
        w, _, _ = optimize(train, n_random=1500, seed=11 + f, default_w=default_w)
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
    train, test = split(frames, 0.6, embargo=1)

    w_free, _, trials = optimize(train)  # unconstrained — expected to overfit
    w_robust, _ = optimize_robust(train)  # constrained + consistency objective

    candidates = {
        "default": DEFAULT_W,
        "free": w_free,
        "robust": w_robust,
        "robust_shrunk_0.5": shrink(w_robust, 0.5),
    }
    train_metrics = {k: evaluate(train, w) for k, w in candidates.items()}
    test_metrics = {k: evaluate(test, w) for k, w in candidates.items()}

    # Decision: best non-default TEST Sharpe; adopt only with a margin AND a Deflated
    # Sharpe gate (penalizes the thousands of weight candidates the search tried).
    default_test_sharpe = test_metrics["default"]["sharpe"]
    nondefault = [k for k in candidates if k != "default"]
    best_name = max(nondefault, key=lambda k: test_metrics[k]["sharpe"])
    best_m = test_metrics[best_name]
    dsr_stats = _adoption_dsr(test, candidates[best_name], trials)
    margin_ok = best_m["sharpe"] >= default_test_sharpe + SHARPE_MARGIN
    adopt = margin_ok and dsr_stats["dsr"] >= DSR_MIN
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
            "deflated_sharpe": dsr_stats,
            "rationale": (
                f"{best_name} best OOS Sharpe ({best_m['sharpe']:.2f}) vs default "
                f"({default_test_sharpe:.2f}); margin≥{SHARPE_MARGIN}={margin_ok}; "
                f"DSR {dsr_stats['dsr']:.2f}≥{DSR_MIN}={dsr_stats['dsr'] >= DSR_MIN} "
                f"(PSR {dsr_stats['psr']:.2f}, {dsr_stats['n_trials']} trials) → keep {chosen_name}"
            ),
        },
    }

    from datetime import datetime

    from app.modules.backtest.models import CalibrationRun
    from app.modules.backtest.repository import save_calibration_run

    await save_calibration_run(CalibrationRun(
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
    ))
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
    w_free, _, _ = optimize(ext_train, default_w=EXTENDED_DEFAULT_W)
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
    from app.modules.backtest.repository import save_calibration_run

    await save_calibration_run(CalibrationRun(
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
    ))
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
    base_train, base_test = split(base_frames, 0.6, embargo=1)
    val_train, val_test = split(val_frames, 0.6, embargo=1)

    w_free, _, trials = optimize(val_train, default_w=VALUE_DEFAULT_W)
    w_robust, _ = optimize_robust(val_train, default_w=VALUE_DEFAULT_W)

    base_eval = {"train": evaluate(base_train, DEFAULT_W), "test": evaluate(base_test, DEFAULT_W)}
    val_candidates = {"val_seed": VALUE_DEFAULT_W, "val_free": w_free, "val_robust": w_robust}
    train_metrics = {"default_8f": base_eval["train"]}
    test_metrics = {"default_8f": base_eval["test"]}
    for name, w in val_candidates.items():
        train_metrics[name] = evaluate(val_train, w)
        test_metrics[name] = evaluate(val_test, w)

    base_test_sharpe = test_metrics["default_8f"]["sharpe"]
    best = max(val_candidates, key=lambda n: test_metrics[n]["sharpe"])
    best_s = test_metrics[best]["sharpe"]
    dsr_stats = _adoption_dsr(val_test, val_candidates[best], trials)
    margin_ok = best_s >= base_test_sharpe + SHARPE_MARGIN
    adopt = margin_ok and dsr_stats["dsr"] >= DSR_MIN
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
            "deflated_sharpe": dsr_stats,
            "rationale": (
                f"best value variant '{best}' OOS Sharpe ({best_s:.2f}) vs 8f default "
                f"({base_test_sharpe:.2f}); margin≥{SHARPE_MARGIN}={margin_ok}; "
                f"DSR {dsr_stats['dsr']:.2f}≥{DSR_MIN}={dsr_stats['dsr'] >= DSR_MIN} → keep {chosen}. "
                f"value IC(full)={ic_full['mean_ic']} t={ic_full['t_stat']}"
            ),
        },
    }

    from datetime import datetime

    from app.modules.backtest.models import CalibrationRun
    from app.modules.backtest.repository import save_calibration_run

    await save_calibration_run(CalibrationRun(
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
    ))
    return result


async def precompute_frames_factors(years: float | None = None) -> list[Frame]:
    """10-factor frames (VALUE-style): production 8 + gross_profitability + low_volatility,
    with release-date-safe fundamentals (gross_profitability needs them)."""
    return await _precompute(FACTOR_IDS, years, with_fundamentals=True)


async def run_calibration_factors() -> dict:
    """Briefing factor-engineering experiments under the DOUBLE gate (margin + DSR):
      H2 — cross-sectional RANK of the 8 scoring factors (default weights)
      H3 — winsorized cross-sectional Z-SCORE of the 8 factors (default weights)
      H4+H5 — add gross_profitability + low_volatility (10-factor, optimized)
    All compared OOS to the 8-factor production default. Adopt none unless OOS beats
    default by >= SHARPE_MARGIN AND DSR >= DSR_MIN. Production/labels untouched here."""
    await init_db()
    base_frames = await precompute_frames()
    _, base_test = split(base_frames, 0.6, embargo=1)
    base_sr = evaluate(base_test, DEFAULT_W)["sharpe"]
    n8 = len(ALGO_IDS)

    def _gate(test_frames: list[Frame], w: np.ndarray, trials: np.ndarray | None = None) -> dict:
        m = evaluate(test_frames, w)
        port, _ = _period_returns(test_frames, w, settings.backtest_top_n, settings.backtest_sector_cap)
        sr, n, sk, ku = _sharpe_moments(port)
        psr = probabilistic_sharpe(sr, n, sk, ku, 0.0)
        if trials is not None and len(trials) > 1:
            tr = np.asarray(trials, dtype=float) / np.sqrt(12.0)
            dsr = deflated_sharpe(sr, n, sk, ku, len(tr), float(tr.var(ddof=1)))
        else:
            dsr = psr
        margin_ok = m["sharpe"] >= base_sr + SHARPE_MARGIN
        adopt = margin_ok and dsr >= DSR_MIN
        return {"oos_sharpe": round(m["sharpe"], 3), "margin_ok": margin_ok,
                "psr": round(psr, 4), "dsr": round(dsr, 4), "adopt": adopt}

    h2 = _gate(_transform_cols(base_test, list(range(n8)), "rank"), DEFAULT_W)
    h3 = _gate(_transform_cols(base_test, list(range(n8)), "zscore"), DEFAULT_W)

    fac_frames = _transform_cols(await precompute_frames_factors(), [n8, n8 + 1], "rank")
    fac_train, fac_test = split(fac_frames, 0.6, embargo=1)
    w_free, _, trials = optimize(fac_train, default_w=FACTOR_DEFAULT_W)
    w_robust, _ = optimize_robust(fac_train, default_w=FACTOR_DEFAULT_W)
    fac_cands = {"seed": FACTOR_DEFAULT_W, "free": w_free, "robust": w_robust}
    fac_best = max(fac_cands, key=lambda k: evaluate(fac_test, fac_cands[k])["sharpe"])
    h45 = _gate(fac_test, fac_cands[fac_best], trials=trials)
    h45["best_variant"] = fac_best

    hypotheses = {"H2_rank": h2, "H3_zscore": h3, "H4H5_quality_lowvol": h45}
    adopted = [k for k, v in hypotheses.items() if v["adopt"]]
    rationale = (
        f"OOS vs 8-factor default (Sharpe {base_sr:.2f}); double gate margin≥{SHARPE_MARGIN} "
        f"& DSR≥{DSR_MIN}. H2 rank Sharpe {h2['oos_sharpe']} (DSR {h2['dsr']}); "
        f"H3 z-score {h3['oos_sharpe']} (DSR {h3['dsr']}); H4+H5 {h45['oos_sharpe']} "
        f"(DSR {h45['dsr']}). Adopted: {adopted or 'none → all stay observability'}."
    )
    result = {
        "experiment": "factor_engineering",
        "n_frames": len(base_frames),
        "test_period": f"{base_test[0].date.date()}→{base_test[-1].date.date()}",
        "baseline_8f_sharpe": round(base_sr, 3),
        "hypotheses": hypotheses,
        "adopted": adopted,
        "rationale": rationale,
    }

    from datetime import datetime

    from app.modules.backtest.models import CalibrationRun
    from app.modules.backtest.repository import save_calibration_run

    await save_calibration_run(CalibrationRun(
        created_at=datetime.now(UTC),
        experiment="factor_engineering",
        full_period=result["test_period"],
        train_period=result["test_period"],
        test_period=result["test_period"],
        n_frames=result["n_frames"],
        weights={},
        train_metrics={},
        test_metrics={k: {"sharpe": v["oos_sharpe"]} for k, v in hypotheses.items()},
        walk_forward=[],
        decision={"adopted": adopted, "rationale": rationale, "hypotheses": hypotheses},
    ))
    return result


RESID_IDS: list[str] = list(MOMENTUM_BREAKOUT.scoring_algos) + ["residual_momentum"]


async def run_calibration_briefing_rest() -> dict:
    """Finish the briefing: H6 residual momentum (9-factor ADD + SWAP for momentum_12_1),
    H8 sector-neutral momentum, H7 turnover + hysteresis no-trade band. Double gate
    (margin + DSR); H7 also reports turnover. Production untouched."""
    await init_db()
    base_frames = await precompute_frames()
    _, base_test = split(base_frames, 0.6, embargo=1)
    base_sr = evaluate(base_test, DEFAULT_W)["sharpe"]
    n8 = len(ALGO_IDS)
    mom_col = ALGO_IDS.index("momentum_12_1")

    # H6 — residual momentum frames (rank the residual column).
    resid_frames = _transform_cols(
        await _precompute(RESID_IDS, None, with_fundamentals=False), [n8], "rank"
    )
    r_train, r_test = split(resid_frames, 0.6, embargo=1)
    rdw = np.array([MOMENTUM_BREAKOUT.weights[a] for a in MOMENTUM_BREAKOUT.scoring_algos] + [EXTENDED_SEED_W])
    rdw = rdw / rdw.sum()
    w_free, _, r_trials = optimize(r_train, default_w=rdw)
    w_rob, _ = optimize_robust(r_train, default_w=rdw)
    r_cands = {"seed": rdw, "free": w_free, "robust": w_rob}
    r_best = max(r_cands, key=lambda k: evaluate(r_test, r_cands[k])["sharpe"])
    h6_add = {**_oos_gate(base_sr, r_test, r_cands[r_best], r_trials), "best_variant": r_best}

    swap_cols = [n8] + [c for c in range(n8) if c != mom_col]  # residual replaces momentum_12_1
    swap_test = [
        Frame(date=f.date, regime=f.regime, scores=f.scores[:, swap_cols], atr_pct=f.atr_pct,
              sector_codes=f.sector_codes, symbol_codes=f.symbol_codes, fwd_ret=f.fwd_ret,
              bench_ret=f.bench_ret, symbols=f.symbols)
        for f in r_test
    ]
    sw_w = np.array([DEFAULT_W[mom_col]] + [DEFAULT_W[c] for c in range(n8) if c != mom_col])
    h6_swap = _oos_gate(base_sr, swap_test, sw_w)

    # H8 — sector-neutral momentum.
    h8 = _oos_gate(base_sr, _sector_neutral_rank(base_test, mom_col), DEFAULT_W)

    # H7 — turnover + hysteresis (turnover-aware cost; band = BUY threshold means no hysteresis).
    def _h7(band: float) -> dict:
        port, turn = _returns_with_turnover(
            base_test, DEFAULT_W, settings.backtest_top_n, settings.backtest_sector_cap, band
        )
        m = metrics_from_monthly(port, _years(base_test))
        return {"oos_sharpe": round(m["sharpe"], 3), "cagr": round(m["cagr"], 4), "turnover": round(turn, 3)}

    h7 = {"no_band_40": _h7(settings.label_buy), "band_35": _h7(35.0), "band_30": _h7(30.0)}
    h7_best = max(("band_35", "band_30"), key=lambda k: h7[k]["oos_sharpe"])
    h7_adopt = h7[h7_best]["oos_sharpe"] >= h7["no_band_40"]["oos_sharpe"] + SHARPE_MARGIN

    hypotheses = {
        "H6_residual_add": h6_add, "H6_residual_swap": h6_swap, "H8_sector_neutral": h8,
        "H7_turnover_hysteresis": {**h7, "best_band": h7_best, "adopt": h7_adopt},
    }
    adopted = [k for k in ("H6_residual_add", "H6_residual_swap", "H8_sector_neutral") if hypotheses[k]["adopt"]]
    if h7_adopt:
        adopted.append("H7_turnover_hysteresis")
    rationale = (
        f"OOS vs 8-factor default (Sharpe {base_sr:.2f}); gate margin≥{SHARPE_MARGIN} & DSR≥{DSR_MIN}. "
        f"H6 add {h6_add['oos_sharpe']} (DSR {h6_add['dsr']}); H6 swap {h6_swap['oos_sharpe']} (DSR {h6_swap['dsr']}); "
        f"H8 {h8['oos_sharpe']} (DSR {h8['dsr']}); H7 turnover no-band={h7['no_band_40']['turnover']}"
        f"@{h7['no_band_40']['oos_sharpe']} vs {h7_best}={h7[h7_best]['turnover']}@{h7[h7_best]['oos_sharpe']}. "
        f"Adopted: {adopted or 'none → all stay observability'}."
    )
    result = {
        "experiment": "briefing_rest", "n_frames": len(base_frames),
        "test_period": f"{base_test[0].date.date()}→{base_test[-1].date.date()}",
        "baseline_8f_sharpe": round(base_sr, 3), "hypotheses": hypotheses,
        "adopted": adopted, "rationale": rationale,
    }

    from datetime import datetime

    from app.modules.backtest.models import CalibrationRun
    from app.modules.backtest.repository import save_calibration_run

    await save_calibration_run(CalibrationRun(
        created_at=datetime.now(UTC), experiment="briefing_rest",
        full_period=result["test_period"], train_period=result["test_period"],
        test_period=result["test_period"], n_frames=result["n_frames"],
        weights={}, train_metrics={},
        test_metrics={
            "H6_add": {"sharpe": h6_add["oos_sharpe"]}, "H6_swap": {"sharpe": h6_swap["oos_sharpe"]},
            "H8": {"sharpe": h8["oos_sharpe"]}, "H7_best": {"sharpe": h7[h7_best]["oos_sharpe"]},
        },
        walk_forward=[], decision={"adopted": adopted, "rationale": rationale, "hypotheses": hypotheses},
    ))
    return result
