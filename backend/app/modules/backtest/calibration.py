"""Weight calibration — look-ahead-safe, fast, deterministic.

Key idea: per-symbol *raw* algo scores do NOT depend on the weights — only the
combination does. So we precompute, once per rebalance, the score matrix +
veto inputs + realized forward return, then evaluate thousands of candidate
weight vectors in milliseconds (combine -> veto -> label -> sector-aware top-N
-> portfolio return). This turns hours of backtesting into seconds.

Methodology: optimize on TRAIN, select once on VALIDATION, and open the
embargoed TEST slice only for the final gate. Walk-forward folds are a separate
stability diagnostic. Adopt calibrated weights ONLY if they hold up
out-of-sample and the point-in-time data audit is safe.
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
from app.modules.backtest.execution import position_period_return
from app.modules.backtest.metrics import beta_alpha, metrics_from_monthly
from app.modules.fundamentals.repository import load_fundamentals_view
from app.modules.market_data.repository import BENCHMARK
from app.modules.pipeline.engine import load_full_panel, run_at
from app.modules.strategy.builtin import MOMENTUM_BREAKOUT
from app.modules.strategy.risk_adjustments import apply_atr_score_penalties, inverse_vol_weights
from app.modules.universe.repository import listing_coverage, listing_periods_map, scoring_universe

ALGO_IDS: list[str] = list(MOMENTUM_BREAKOUT.scoring_algos)
DEFAULT_W = np.array([MOMENTUM_BREAKOUT.weights[a] for a in ALGO_IDS], dtype=float)

# --- Extended scoring set (legacy research campaign) -------------------------
# The current production scoring algos + 3 observability candidates.
# vol_filter & low_risk_momentum are price-only; quality_value_momentum needs
# release-date-safe fundamentals (attached per rebalance frame, see
# precompute_frames_extended). Seed weights are small so the default-equivalent
# production allocation is barely perturbed before re-normalization.
EXTENDED_ADDED: list[str] = ["vol_filter", "low_risk_momentum", "quality_value_momentum"]
EXTENDED_IDS: list[str] = list(MOMENTUM_BREAKOUT.scoring_algos) + EXTENDED_ADDED
EXTENDED_SEED_W = 0.03  # per added factor, before re-normalization


def _extended_default_w() -> np.ndarray:
    """Production weights plus three small factor seeds, then re-normalized."""
    w = np.array(
        [MOMENTUM_BREAKOUT.weights[a] for a in MOMENTUM_BREAKOUT.scoring_algos]
        + [EXTENDED_SEED_W] * len(EXTENDED_ADDED),
        dtype=float,
    )
    return w / w.sum()


EXTENDED_DEFAULT_W = _extended_default_w()

# --- Value factor experiment (H1) -------------------------------------------
# Production + value_composite (E/P + B/P, cross-sectional rank). value needs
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
    period_end: pd.Timestamp | None = None
    symbols: tuple[str, ...] = ()  # global symbol identity for deterministic diagnostics
    realized_vol: np.ndarray | None = None  # daily 120d vol for live inverse-vol sizing
    execution_valid: np.ndarray | None = None  # exact planned exit available per symbol


async def _precompute(
    algo_ids: list[str], years: float | None, with_fundamentals: bool
) -> list[Frame]:
    """Shared frame builder. `scores` columns follow `algo_ids` order.

    If `with_fundamentals`, attach release-date-safe fundamentals per rebalance
    (Fundamentals.release_date <= t) so fundamentals-driven algos
    (quality_value_momentum) produce point-in-time historical scores. Analyst
    data is intentionally NOT passed (snapshot-only → would be look-ahead)."""
    panel, sector_of, candidates = await load_full_panel()
    listing_periods = await listing_periods_map()
    bench = panel[BENCHMARK]
    end = bench.index.max()
    # Use the maximum usable history (factors need ~14 months lookback).
    start = bench.index.min() + pd.DateOffset(months=15)
    if years:
        start = max(start, end - pd.DateOffset(years=years))
    rebal = _rebalance_dates(bench.index, start, end)
    one_side_cost = settings.backtest_slippage_bps / 10_000.0

    frames: list[Frame] = []
    for i in range(len(rebal) - 1):
        t, t_next = rebal[i], rebal[i + 1]
        # t+1 execution — same convention as engine.py: the signal needs
        # day-t's close, so fwd_ret (the calibration label) must be measured
        # from the NEXT trading day's close. Filling at t inflates momentum
        # labels via the overnight drift and biases every adoption gate.
        d_enter = _next_trading_day(bench.index, t)
        d_exit = _next_trading_day(bench.index, t_next)
        if d_enter is None or d_exit is None:
            continue
        fmap = await load_fundamentals_view(t.to_pydatetime()) if with_fundamentals else None
        scored = run_at(
            panel,
            sector_of,
            candidates,
            t,
            fundamentals_map=fmap,
            listing_periods=listing_periods or None,
        )
        if not scored:
            continue
        regime = scored[0].regime or "UNKNOWN"
        rows, atr, realized_vol, secs, syms, fwd, execution_valid = [], [], [], [], [], [], []
        for ss in scored:
            df = panel.get(ss.symbol)
            execution = position_period_return(
                df,
                bench.index,
                d_enter,
                d_exit,
                stop_loss=settings.monthly_stop_loss_pct,
                one_side_cost=one_side_cost,
                ppf_annual=settings.ppf_annual,
                ppf_settle_sessions=settings.ppf_settle_sessions,
            )
            rows.append([ss.scores.get(a, np.nan) for a in algo_ids])
            atr.append(ss.features.get("atr_pct", np.nan))
            realized_vol.append(ss.features.get("realized_vol_120d", np.nan))
            secs.append(ss.sector or "?")
            syms.append(ss.symbol)
            fwd.append(execution.ret)
            execution_valid.append(execution.status != "unresolved_exit")
        if not syms:
            continue
        sec_codes = np.unique(secs, return_inverse=True)[1]
        sym_codes = np.argsort(np.argsort(np.array(syms)))  # rank → alphabetical tie-break
        b_e, b_x = _price_at(bench, d_enter), _price_at(bench, d_exit)
        b_ret = (b_x / b_e - 1.0) if b_e and b_x else 0.0
        frames.append(
            Frame(
                date=t, period_end=t_next, regime=regime, scores=np.array(rows, dtype=float),
                atr_pct=np.array(atr, dtype=float), sector_codes=sec_codes,
                symbol_codes=sym_codes, fwd_ret=np.array(fwd, dtype=float), bench_ret=b_ret,
                symbols=tuple(syms),
                realized_vol=np.array(realized_vol, dtype=float),
                execution_valid=np.array(execution_valid, dtype=bool),
            )
        )
    return frames


async def precompute_frames(years: float | None = None) -> list[Frame]:
    """Current production-factor frames (price-only; columns = ALGO_IDS)."""
    return await _precompute(ALGO_IDS, years, with_fundamentals=False)


async def precompute_frames_extended(years: float | None = None) -> list[Frame]:
    """Production-plus-three frames. Attaches release-date-safe
    fundamentals per frame so quality_value_momentum scores point-in-time."""
    return await _precompute(EXTENDED_IDS, years, with_fundamentals=True)


async def precompute_frames_value(years: float | None = None) -> list[Frame]:
    """Production-plus-value frames, with
    release-date-safe fundamentals so value (E/P+B/P) scores point-in-time."""
    return await _precompute(VALUE_IDS, years, with_fundamentals=True)


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    """Spearman rho with average ranks for ties; degenerate inputs → 0."""
    mask = np.isfinite(a) & np.isfinite(b)
    if mask.sum() < 3:
        return 0.0
    ra = pd.Series(a[mask]).rank(method="average").to_numpy(dtype=float)
    rb = pd.Series(b[mask]).rank(method="average").to_numpy(dtype=float)
    ra = ra - ra.mean()
    rb = rb - rb.mean()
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
    centered = a - mu
    m2 = float((centered**2).mean())
    if m2 <= 0:
        return 0.0, n, 0.0, 3.0
    skew = float((centered**3).mean() / (m2 ** 1.5))
    kurt = float((centered**4).mean() / (m2 * m2))
    return float(mu / sd), n, skew, kurt


@dataclass(frozen=True, slots=True)
class TrialStats:
    """Search breadth summarized as effective independent return paths."""

    sharpes: np.ndarray
    effective_n: int
    unique_n: int
    sr_var_annual: float

    def __len__(self) -> int:
        return len(self.sharpes)

    def __array__(self, dtype=None, copy=None):
        del copy
        return np.asarray(self.sharpes, dtype=dtype)


def _trial_stats(sharpes: list[float], return_paths: list[list[float]]) -> TrialStats:
    """Estimate effective trials from the return-path correlation eigenvalues.

    Thousands of nearby weight vectors are not thousands of independent tests.
    The participation ratio of the standardized path matrix provides a bounded,
    deterministic effective dimension; duplicate paths are removed first.
    """
    sr = np.asarray(sharpes, dtype=float)
    paths = np.asarray(return_paths, dtype=float)
    if len(paths) == 0:
        return TrialStats(sr, 1, 0, 0.0)
    unique_paths, unique_idx = np.unique(np.round(paths, 12), axis=0, return_index=True)
    unique_sr = sr[unique_idx]
    valid = np.isfinite(unique_paths).all(axis=1)
    unique_paths, unique_sr = unique_paths[valid], unique_sr[valid]
    if len(unique_paths) <= 1 or unique_paths.shape[1] <= 1:
        variance = float(unique_sr.var(ddof=1)) if len(unique_sr) > 1 else 0.0
        return TrialStats(sr, max(1, len(unique_paths)), len(unique_paths), variance)
    means = unique_paths.mean(axis=1, keepdims=True)
    stds = unique_paths.std(axis=1, ddof=1, keepdims=True)
    nonconstant = stds[:, 0] > 0
    standardized = (unique_paths[nonconstant] - means[nonconstant]) / stds[nonconstant]
    if len(standardized) <= 1:
        effective = 1
    else:
        singular = np.linalg.svd(standardized, full_matrices=False, compute_uv=False)
        eigenvalues = singular**2 / max(1, standardized.shape[1] - 1)
        denom = float((eigenvalues**2).sum())
        effective = int(np.ceil((float(eigenvalues.sum()) ** 2) / denom)) if denom > 0 else 1
    variance = float(unique_sr.var(ddof=1)) if len(unique_sr) > 1 else 0.0
    return TrialStats(sr, max(1, effective), len(unique_paths), variance)


def _combine_trial_stats(*groups: TrialStats) -> TrialStats:
    """Conservatively combine independent search families for one final DSR gate.

    Cross-family return-path correlations are no longer available after each
    optimizer is summarized, so effective dimensions are added (capped at the
    searched count) rather than pretending the searches were one trial.
    """
    populated = [group for group in groups if len(group)]
    if not populated:
        return TrialStats(np.array([], dtype=float), 1, 0, 0.0)
    sharpes = np.concatenate([group.sharpes for group in populated])
    effective = min(len(sharpes), sum(group.effective_n for group in populated))
    unique = sum(group.unique_n for group in populated)
    variance = float(sharpes.var(ddof=1)) if len(sharpes) > 1 else 0.0
    return TrialStats(sharpes, max(1, effective), unique, variance)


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


def _trial_dsr_inputs(trials_annual: np.ndarray | TrialStats) -> tuple[int, int, float]:
    if isinstance(trials_annual, TrialStats):
        return (
            trials_annual.effective_n,
            len(trials_annual),
            trials_annual.sr_var_annual / 12.0,
        )
    trials_pp = np.asarray(trials_annual, dtype=float) / np.sqrt(12.0)
    total = int(len(trials_pp))
    variance = float(trials_pp.var(ddof=1)) if total > 1 else 0.0
    return total, total, variance


def _adoption_dsr(
    test_frames: list[Frame], w: np.ndarray, trials_annual: np.ndarray | TrialStats
) -> dict:
    """PSR + DSR for weight `w` on its TEST returns, deflated by the search breadth
    (`trials_annual` = annualized Sharpes optimize evaluated; converted to per-period)."""
    port, _ = _period_returns(test_frames, w, settings.backtest_top_n, settings.backtest_sector_cap)
    sr, n, skew, kurt = _sharpe_moments(port)
    n_trials, searched_trials, sr_var = _trial_dsr_inputs(trials_annual)
    return {
        "per_period_sharpe": round(sr, 4), "n": n, "skew": round(skew, 3),
        "kurtosis": round(kurt, 3), "n_trials": n_trials,
        "searched_trials": searched_trials,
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
            date=f.date, period_end=f.period_end, regime=f.regime, scores=S, atr_pct=f.atr_pct,
            sector_codes=f.sector_codes, symbol_codes=f.symbol_codes,
            fwd_ret=f.fwd_ret, bench_ret=f.bench_ret, symbols=f.symbols,
            realized_vol=f.realized_vol,
            execution_valid=f.execution_valid,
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
            date=f.date, period_end=f.period_end, regime=f.regime, scores=S, atr_pct=f.atr_pct,
            sector_codes=f.sector_codes, symbol_codes=f.symbol_codes,
            fwd_ret=f.fwd_ret, bench_ret=f.bench_ret, symbols=f.symbols,
            realized_vol=f.realized_vol,
            execution_valid=f.execution_valid,
        ))
    return out


def _oos_gate(
    base_sr: float,
    test_frames: list[Frame],
    w: np.ndarray,
    trials: np.ndarray | TrialStats | None = None,
    *,
    selected_on_validation: bool = True,
    evidence_safe: bool = True,
) -> dict:
    """OOS double gate vs production baseline: margin and DSR must both pass."""
    m = evaluate(test_frames, w)
    port, _ = _period_returns(test_frames, w, settings.backtest_top_n, settings.backtest_sector_cap)
    sr, n, sk, ku = _sharpe_moments(port)
    psr = probabilistic_sharpe(sr, n, sk, ku, 0.0)
    if trials is not None and len(trials) > 1:
        effective_n, _, sr_var = _trial_dsr_inputs(trials)
        dsr = deflated_sharpe(sr, n, sk, ku, effective_n, sr_var)
    else:
        dsr = psr
    margin_ok = m["sharpe"] >= base_sr + SHARPE_MARGIN
    execution_safe = _execution_evidence_safe(
        test_frames, w, settings.backtest_top_n, settings.backtest_sector_cap
    )
    adoption_evidence_safe = evidence_safe and execution_safe
    return {
        "oos_sharpe": round(m["sharpe"], 3),
        "margin_ok": margin_ok,
        "psr": round(psr, 4),
        "dsr": round(dsr, 4),
        "selected_on_validation": selected_on_validation,
        "pit_evidence_safe": evidence_safe,
        "execution_safe": execution_safe,
        "evidence_safe": adoption_evidence_safe,
        "adopt": (
            selected_on_validation
            and margin_ok
            and dsr >= DSR_MIN
            and adoption_evidence_safe
        ),
    }


def _selected_indices(f: Frame, w: np.ndarray, top_n: int, cap: int) -> list[int]:
    denom = w.sum()
    buy_thr = settings.label_buy
    sf = np.where(np.isnan(f.scores), 0.0, f.scores)
    combined = (sf * w).sum(axis=1) / denom
    combined = apply_atr_score_penalties(combined, f.atr_pct)
    capv = np.full(combined.shape, 100.0)
    if f.regime == "PANIC":
        capv = np.minimum(capv, settings.veto_panic_cap)
    if f.regime == "BEAR":
        capv = np.minimum(capv, settings.veto_bear_cap)
    hv = np.isfinite(f.atr_pct) & (f.atr_pct > settings.high_vol_atr_pct)
    capv = np.where(hv, np.minimum(capv, settings.veto_high_vol_cap), capv)
    combined = np.minimum(combined, capv)
    order = np.lexsort((f.symbol_codes, -combined))
    picks: list[int] = []
    per_sector: dict[int, int] = {}
    for idx in order:
        if combined[idx] < buy_thr:
            break
        sector = int(f.sector_codes[idx])
        if per_sector.get(sector, 0) >= cap:
            continue
        picks.append(int(idx))
        per_sector[sector] = per_sector.get(sector, 0) + 1
        if len(picks) >= top_n:
            break
    return picks


def _execution_evidence_safe(
    frames: list[Frame], w: np.ndarray, top_n: int, cap: int
) -> bool:
    for frame in frames:
        picks = _selected_indices(frame, w, top_n, cap)
        if (
            picks
            and frame.execution_valid is not None
            and not bool(frame.execution_valid[picks].all())
        ):
            return False
    return True


def _period_returns(frames: list[Frame], w: np.ndarray, top_n: int, cap: int) -> tuple[list[float], list[float]]:
    port, bench = [], []
    for f in frames:
        picks = _selected_indices(f, w, top_n, cap)
        if picks and settings.position_sizing == "inverse_vol":
            vols = (
                [float(f.realized_vol[i]) for i in picks]
                if f.realized_vol is not None
                else [None] * len(picks)
            )
            weights = inverse_vol_weights(vols)
            ret = float(
                sum(weight * float(f.fwd_ret[i]) for weight, i in zip(weights, picks, strict=True))
            )
        else:
            ret = float(f.fwd_ret[picks].mean()) if picks else 0.0
        port.append(ret)
        bench.append(f.bench_ret)
    return port, bench


def _years(frames: list[Frame]) -> float:
    if not frames:
        return 1e-6
    if frames[-1].period_end is not None:
        return max(
            (pd.Timestamp(frames[-1].period_end) - frames[0].date).days / 365.25,
            1e-6,
        )
    return max(len(frames) / 12.0, 1e-6)


def _frame_period(frames: list[Frame]) -> str:
    if not frames:
        return ""
    end = frames[-1].period_end or frames[-1].date
    return f"{frames[0].date.date()}→{pd.Timestamp(end).date()}"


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


def _sharpe_and_returns(
    frames: list[Frame], w: np.ndarray, top_n: int, cap: int
) -> tuple[float, list[float]]:
    port, _ = _period_returns(frames, w, top_n, cap)
    a = np.asarray(port, dtype=float)
    sd = a.std(ddof=1) if len(a) > 1 else 0.0
    sharpe = float(a.mean() / sd * np.sqrt(12)) if sd > 0 else 0.0
    return sharpe, port


def optimize(
    frames: list[Frame], n_random: int = 4000, cap_weight: float = 0.35, seed: int = 7,
    default_w: np.ndarray | None = None,
) -> tuple[np.ndarray, float, TrialStats]:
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
    trial_returns: list[list[float]] = []
    best_w = default_w.copy()
    best_s, best_returns = _sharpe_and_returns(frames, best_w, top_n, cap)
    trials.append(best_s)
    trial_returns.append(best_returns)
    for w in candidates:
        s, returns = _sharpe_and_returns(frames, w, top_n, cap)
        trials.append(s)
        trial_returns.append(returns)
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
                s, returns = _sharpe_and_returns(frames, w, top_n, cap)
                trials.append(s)
                trial_returns.append(returns)
                if s > best_s + 1e-9:
                    best_s, best_w, improved = s, w, True
        if not improved:
            step /= 2
            if step < 0.005:
                break
    return best_w, best_s, _trial_stats(trials, trial_returns)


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


def split_train_validation_test(
    frames: list[Frame], train_frac: float = 0.55, validation_frac: float = 0.20
) -> tuple[list[Frame], list[Frame], list[Frame]]:
    """Chronological three-way split with one full forward-label embargo per boundary."""
    n = len(frames)
    train_end = int(n * train_frac)
    validation_end = int(n * (train_frac + validation_frac))
    train = frames[:train_end]
    validation = frames[train_end + 1 : validation_end]
    test = frames[validation_end + 1 :]
    if min(len(train), len(validation), len(test)) < 3:
        raise ValueError("not enough frames for train/validation/test with embargoes")
    return train, validation, test


def walk_forward(
    frames: list[Frame], folds: int = 3,
    default_w: np.ndarray | None = None, algo_ids: list[str] | None = None,
) -> list[dict]:
    """Rolling optimize→test. Each fold optimizes on data before the test block.
    `default_w`/`algo_ids` default to the current production set."""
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
        # Drop the boundary frame from training: its t+1 exit occurs after the
        # first test signal and would otherwise leak one execution-day price.
        train = frames[: max(0, train_end - 1)]
        test = frames[test_start:test_end]
        if len(train) < 6 or len(test) < 3:
            continue
        w, _, _ = optimize(train, n_random=1500, seed=11 + f, default_w=default_w)
        out.append({
            "fold": f + 1,
            "train_period": _frame_period(train),
            "test_period": _frame_period(test),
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


async def _point_in_time_evidence() -> tuple[dict, bool]:
    """Data gate shared by every calibration campaign, not only production."""
    audit = await listing_coverage(await scoring_universe())
    safe = bool(audit["survivorship_safe"] and audit["sector_history_safe"])
    return audit, safe


async def run_calibration() -> dict:
    await init_db()
    frames = await precompute_frames()
    universe_audit, evidence_safe = await _point_in_time_evidence()
    train, validation, test = split_train_validation_test(frames)

    w_free, _, trials = optimize(train)  # unconstrained — expected to overfit
    w_robust, _ = optimize_robust(train)  # constrained + consistency objective

    candidates = {
        "default": DEFAULT_W,
        "free": w_free,
        "robust": w_robust,
        "robust_shrunk_0.5": shrink(w_robust, 0.5),
    }
    train_metrics = {k: evaluate(train, w) for k, w in candidates.items()}
    validation_metrics = {k: evaluate(validation, w) for k, w in candidates.items()}
    validation_trials = _trial_stats(
        [metrics["sharpe"] for metrics in validation_metrics.values()],
        [
            _period_returns(
                validation, w, settings.backtest_top_n, settings.backtest_sector_cap
            )[0]
            for w in candidates.values()
        ],
    )
    all_trials = _combine_trial_stats(trials, validation_trials)

    # VALIDATION may select the default. TEST is opened only for the default
    # baseline and, if different, the one selected candidate.
    default_validation_sharpe = validation_metrics["default"]["sharpe"]
    best_name = max(candidates, key=lambda k: validation_metrics[k]["sharpe"])
    test_metrics = {"default": evaluate(test, DEFAULT_W)}
    if best_name != "default":
        test_metrics[best_name] = evaluate(test, candidates[best_name])
    default_test_sharpe = test_metrics["default"]["sharpe"]
    best_m = test_metrics[best_name]
    dsr_stats = _adoption_dsr(test, candidates[best_name], all_trials)
    margin_ok = best_m["sharpe"] >= default_test_sharpe + SHARPE_MARGIN
    execution_safe = _execution_evidence_safe(
        test, candidates[best_name], settings.backtest_top_n, settings.backtest_sector_cap
    )
    adoption_evidence_safe = evidence_safe and execution_safe
    adopt = margin_ok and dsr_stats["dsr"] >= DSR_MIN and adoption_evidence_safe
    chosen_name = best_name if adopt else "default"
    chosen_w = candidates[chosen_name]

    result = {
        "n_frames": len(frames),
        "full_period": _frame_period(frames),
        "train_period": _frame_period(train),
        "validation_period": _frame_period(validation),
        "test_period": _frame_period(test),
        "weights": {k: weights_dict(w) for k, w in candidates.items()},
        "train_metrics": train_metrics,
        "validation_metrics": validation_metrics,
        "test_metrics": test_metrics,
        "walk_forward": walk_forward(frames, folds=3),
        "decision": {
            "chosen": chosen_name,
            "adopt_calibrated": adopt,
            "chosen_weights": weights_dict(chosen_w),
            "deflated_sharpe": dsr_stats,
            "universe": universe_audit,
            "pit_evidence_safe": evidence_safe,
            "execution_safe": execution_safe,
            "evidence_safe": adoption_evidence_safe,
            "rationale": (
                f"{best_name} selected on VALIDATION "
                f"({validation_metrics[best_name]['sharpe']:.2f} vs default "
                f"{default_validation_sharpe:.2f}); untouched TEST Sharpe "
                f"{best_m['sharpe']:.2f} vs default {default_test_sharpe:.2f}; "
                f"margin≥{SHARPE_MARGIN}={margin_ok}; "
                f"DSR {dsr_stats['dsr']:.2f}≥{DSR_MIN}={dsr_stats['dsr'] >= DSR_MIN} "
                f"PIT-universe-safe={evidence_safe}; exact-exits-safe={execution_safe}; "
                f"(PSR {dsr_stats['psr']:.2f}, {dsr_stats['n_trials']} trials) → keep {chosen_name}"
            ),
        },
    }

    from datetime import datetime

    from app.modules.backtest.models import CalibrationRun
    from app.modules.backtest.repository import save_calibration_run

    await save_calibration_run(CalibrationRun(
        created_at=datetime.now(UTC),
        experiment="production",
        full_period=result["full_period"],
        train_period=result["train_period"],
        validation_period=result["validation_period"],
        test_period=result["test_period"],
        n_frames=result["n_frames"],
        weights=result["weights"],
        train_metrics=result["train_metrics"],
        validation_metrics=result["validation_metrics"],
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
      (a) current production factors
      (b) production + 3 factors, small seed
      (c) extended free-optimized
      (d) extended robust-constrained
    Adopt only after validation selection, untouched TEST margin+DSR, and PIT
    universe/sector-history gates all pass.
    """
    await init_db()
    universe_audit, evidence_safe = await _point_in_time_evidence()
    base_frames = await precompute_frames()
    ext_frames = await precompute_frames_extended()

    base_train, base_validation, base_test = split_train_validation_test(base_frames)
    ext_train, ext_validation, ext_test = split_train_validation_test(ext_frames)

    # Extended optimized variants (k inferred from frames; seeded from the prior).
    w_free, _, trials = optimize(ext_train, default_w=EXTENDED_DEFAULT_W)
    w_robust, _ = optimize_robust(ext_train, default_w=EXTENDED_DEFAULT_W)

    # Baseline and extended candidates use their corresponding aligned frames.
    base_eval = {
        "train": evaluate(base_train, DEFAULT_W),
        "validation": evaluate(base_validation, DEFAULT_W),
        "test": evaluate(base_test, DEFAULT_W),
    }
    ext_candidates = {
        "ext_seed": EXTENDED_DEFAULT_W,
        "ext_free": w_free,
        "ext_robust": w_robust,
    }
    train_metrics = {"default_production": base_eval["train"]}
    validation_metrics = {"default_production": base_eval["validation"]}
    for name, w in ext_candidates.items():
        train_metrics[name] = evaluate(ext_train, w)
        validation_metrics[name] = evaluate(ext_validation, w)
    validation_specs = {
        "default_production": (base_validation, DEFAULT_W),
        **{name: (ext_validation, w) for name, w in ext_candidates.items()},
    }
    validation_trials = _trial_stats(
        [metrics["sharpe"] for metrics in validation_metrics.values()],
        [
            _period_returns(
                frames, w, settings.backtest_top_n, settings.backtest_sector_cap
            )[0]
            for frames, w in validation_specs.values()
        ],
    )
    all_trials = _combine_trial_stats(trials, validation_trials)

    # Include the production default in selection; if it wins, no alternative
    # is allowed a second chance on TEST.
    selected = max(validation_metrics, key=lambda n: validation_metrics[n]["sharpe"])
    test_metrics = {"default_production": base_eval["test"]}
    if selected != "default_production":
        test_metrics[selected] = evaluate(ext_test, ext_candidates[selected])
    base_test_sharpe = test_metrics["default_production"]["sharpe"]
    selected_test_sharpe = test_metrics[selected]["sharpe"]
    selected_w = DEFAULT_W if selected == "default_production" else ext_candidates[selected]
    selected_frames = base_test if selected == "default_production" else ext_test
    dsr_stats = _adoption_dsr(selected_frames, selected_w, all_trials)
    margin_ok = selected_test_sharpe >= base_test_sharpe + SHARPE_MARGIN
    execution_safe = _execution_evidence_safe(
        selected_frames,
        selected_w,
        settings.backtest_top_n,
        settings.backtest_sector_cap,
    )
    adoption_evidence_safe = evidence_safe and execution_safe
    adopt = margin_ok and dsr_stats["dsr"] >= DSR_MIN and adoption_evidence_safe
    chosen = selected if adopt else "default_production"

    weights_out = {"default_production": weights_dict(DEFAULT_W)}
    for name, w in ext_candidates.items():
        weights_out[name] = weights_dict(w, EXTENDED_IDS)

    result = {
        "experiment": "extended_factors",
        "added_factors": EXTENDED_ADDED,
        "production_factor_count": len(ALGO_IDS),
        "extended_factor_count": len(EXTENDED_IDS),
        "n_frames_production": len(base_frames),
        "n_frames_extended": len(ext_frames),
        "full_period": _frame_period(ext_frames),
        "train_period": _frame_period(ext_train),
        "validation_period": _frame_period(ext_validation),
        "test_period": _frame_period(ext_test),
        "weights": weights_out,
        "train_metrics": train_metrics,
        "validation_metrics": validation_metrics,
        "test_metrics": test_metrics,
        "walk_forward": walk_forward(
            ext_frames, folds=3, default_w=EXTENDED_DEFAULT_W, algo_ids=EXTENDED_IDS
        ),
        "decision": {
            "chosen": chosen,
            "adopt_extended": adopt,
            "selected_on_validation": selected,
            "chosen_weights": weights_out[chosen],
            "deflated_sharpe": dsr_stats,
            "universe": universe_audit,
            "pit_evidence_safe": evidence_safe,
            "execution_safe": execution_safe,
            "evidence_safe": adoption_evidence_safe,
            "rationale": (
                f"'{selected}' selected on validation; untouched TEST Sharpe "
                f"({selected_test_sharpe:.2f}) "
                f"{'beats' if margin_ok else 'does NOT beat'} production default "
                f"({base_test_sharpe:.2f}) by margin {SHARPE_MARGIN} and DSR "
                f"{dsr_stats['dsr']:.2f}; PIT-universe-safe={evidence_safe}; "
                f"exact-exits-safe={execution_safe} → keep {chosen}"
            ),
        },
    }

    from datetime import datetime

    from app.modules.backtest.models import CalibrationRun
    from app.modules.backtest.repository import save_calibration_run

    await save_calibration_run(CalibrationRun(
        created_at=datetime.now(UTC),
        experiment="extended_factors",
        full_period=result["full_period"],
        train_period=result["train_period"],
        validation_period=result["validation_period"],
        test_period=result["test_period"],
        n_frames=result["n_frames_extended"],
        weights=result["weights"],
        train_metrics=result["train_metrics"],
        validation_metrics=result["validation_metrics"],
        test_metrics=result["test_metrics"],
        walk_forward=result["walk_forward"],
        decision=result["decision"],
    ))
    return result


async def run_calibration_value() -> dict:
    """H1: does adding a value factor (E/P + B/P, cross-sectional rank) to the
    production scoring set improve OOS? Select on validation; adopt only after
    untouched TEST margin+DSR and PIT data gates pass. Also report standalone IC
    (Spearman score vs forward return) + t-stat."""
    await init_db()
    universe_audit, evidence_safe = await _point_in_time_evidence()
    base_frames = await precompute_frames()
    val_frames = await precompute_frames_value()
    base_train, base_validation, base_test = split_train_validation_test(base_frames)
    val_train, val_validation, val_test = split_train_validation_test(val_frames)

    w_free, _, trials = optimize(val_train, default_w=VALUE_DEFAULT_W)
    w_robust, _ = optimize_robust(val_train, default_w=VALUE_DEFAULT_W)

    base_eval = {
        "train": evaluate(base_train, DEFAULT_W),
        "validation": evaluate(base_validation, DEFAULT_W),
        "test": evaluate(base_test, DEFAULT_W),
    }
    val_candidates = {"val_seed": VALUE_DEFAULT_W, "val_free": w_free, "val_robust": w_robust}
    train_metrics = {"default_production": base_eval["train"]}
    validation_metrics = {"default_production": base_eval["validation"]}
    for name, w in val_candidates.items():
        train_metrics[name] = evaluate(val_train, w)
        validation_metrics[name] = evaluate(val_validation, w)
    validation_specs = {
        "default_production": (base_validation, DEFAULT_W),
        **{name: (val_validation, w) for name, w in val_candidates.items()},
    }
    validation_trials = _trial_stats(
        [metrics["sharpe"] for metrics in validation_metrics.values()],
        [
            _period_returns(
                frames, w, settings.backtest_top_n, settings.backtest_sector_cap
            )[0]
            for frames, w in validation_specs.values()
        ],
    )
    all_trials = _combine_trial_stats(trials, validation_trials)

    selected = max(validation_metrics, key=lambda n: validation_metrics[n]["sharpe"])
    test_metrics = {"default_production": base_eval["test"]}
    if selected != "default_production":
        test_metrics[selected] = evaluate(val_test, val_candidates[selected])
    base_test_sharpe = test_metrics["default_production"]["sharpe"]
    selected_test_sharpe = test_metrics[selected]["sharpe"]
    selected_w = DEFAULT_W if selected == "default_production" else val_candidates[selected]
    selected_frames = base_test if selected == "default_production" else val_test
    dsr_stats = _adoption_dsr(selected_frames, selected_w, all_trials)
    margin_ok = selected_test_sharpe >= base_test_sharpe + SHARPE_MARGIN
    execution_safe = _execution_evidence_safe(
        selected_frames,
        selected_w,
        settings.backtest_top_n,
        settings.backtest_sector_cap,
    )
    adoption_evidence_safe = evidence_safe and execution_safe
    adopt = margin_ok and dsr_stats["dsr"] >= DSR_MIN and adoption_evidence_safe
    chosen = selected if adopt else "default_production"

    weights_out = {"default_production": weights_dict(DEFAULT_W)}
    for name, w in val_candidates.items():
        weights_out[name] = weights_dict(w, VALUE_IDS)

    value_col = VALUE_IDS.index("value_composite")
    ic_train = factor_ic(val_train, value_col)
    ic_validation = factor_ic(val_validation, value_col)

    result = {
        "experiment": "value_factor",
        "added_factors": VALUE_ADDED,
        "production_factor_count": len(ALGO_IDS),
        "value_factor_count": len(VALUE_IDS),
        "n_frames_production": len(base_frames),
        "n_frames_value": len(val_frames),
        "full_period": _frame_period(val_frames),
        "train_period": _frame_period(val_train),
        "validation_period": _frame_period(val_validation),
        "test_period": _frame_period(val_test),
        "weights": weights_out,
        "train_metrics": train_metrics,
        "validation_metrics": validation_metrics,
        "test_metrics": test_metrics,
        "value_ic": {"train": ic_train, "validation": ic_validation},
        "walk_forward": walk_forward(val_frames, folds=3, default_w=VALUE_DEFAULT_W, algo_ids=VALUE_IDS),
        "decision": {
            "chosen": chosen,
            "adopt_value": adopt,
            "selected_on_validation": selected,
            "chosen_weights": weights_out[chosen],
            "deflated_sharpe": dsr_stats,
            "universe": universe_audit,
            "pit_evidence_safe": evidence_safe,
            "execution_safe": execution_safe,
            "evidence_safe": adoption_evidence_safe,
            "rationale": (
                f"value variant '{selected}' selected on validation; untouched TEST Sharpe "
                f"({selected_test_sharpe:.2f}) vs production default "
                f"({base_test_sharpe:.2f}); margin≥{SHARPE_MARGIN}={margin_ok}; "
                f"DSR {dsr_stats['dsr']:.2f}≥{DSR_MIN}={dsr_stats['dsr'] >= DSR_MIN}; "
                f"PIT-universe-safe={evidence_safe}; exact-exits-safe={execution_safe} "
                f"→ keep {chosen}. "
                f"value IC(validation)={ic_validation['mean_ic']} "
                f"t={ic_validation['t_stat']}"
            ),
        },
    }

    from datetime import datetime

    from app.modules.backtest.models import CalibrationRun
    from app.modules.backtest.repository import save_calibration_run

    await save_calibration_run(CalibrationRun(
        created_at=datetime.now(UTC),
        experiment="value_factor",
        full_period=result["full_period"],
        train_period=result["train_period"],
        validation_period=result["validation_period"],
        test_period=result["test_period"],
        n_frames=result["n_frames_value"],
        weights=result["weights"],
        train_metrics=result["train_metrics"],
        validation_metrics=result["validation_metrics"],
        test_metrics=result["test_metrics"],
        walk_forward=result["walk_forward"],
        decision=result["decision"],
    ))
    return result


async def precompute_frames_factors(years: float | None = None) -> list[Frame]:
    """Production plus gross-profitability and low-volatility factor frames."""
    return await _precompute(FACTOR_IDS, years, with_fundamentals=True)


async def run_calibration_factors() -> dict:
    """Select one H2/H3/H4+H5 family on VALIDATION, then open TEST once.

    The DSR search breadth combines the factor-weight optimizer with the family
    comparison. Non-selected families stay sealed on TEST and cannot be adopted.
    """
    await init_db()
    universe_audit, evidence_safe = await _point_in_time_evidence()
    base_frames = await precompute_frames()
    base_train, base_validation, base_test = split_train_validation_test(base_frames)
    n_production = len(ALGO_IDS)

    fac_frames = _transform_cols(
        await precompute_frames_factors(),
        [n_production, n_production + 1],
        "rank",
    )
    fac_train, fac_validation, fac_test = split_train_validation_test(fac_frames)
    w_free, _, optimizer_trials = optimize(fac_train, default_w=FACTOR_DEFAULT_W)
    w_robust, _ = optimize_robust(fac_train, default_w=FACTOR_DEFAULT_W)
    fac_cands = {"seed": FACTOR_DEFAULT_W, "free": w_free, "robust": w_robust}
    fac_best = max(
        fac_cands, key=lambda k: evaluate(fac_validation, fac_cands[k])["sharpe"]
    )

    validation_specs: dict[str, tuple[list[Frame], np.ndarray]] = {
        "default_production": (base_validation, DEFAULT_W),
        "H2_rank": (
            _transform_cols(base_validation, list(range(n_production)), "rank"),
            DEFAULT_W,
        ),
        "H3_zscore": (
            _transform_cols(base_validation, list(range(n_production)), "zscore"),
            DEFAULT_W,
        ),
        "H4H5_quality_lowvol": (fac_validation, fac_cands[fac_best]),
    }
    validation_metrics = {
        name: evaluate(frames, weights)
        for name, (frames, weights) in validation_specs.items()
    }
    validation_paths = [
        _period_returns(
            frames,
            weights,
            settings.backtest_top_n,
            settings.backtest_sector_cap,
        )[0]
        for frames, weights in validation_specs.values()
    ]
    family_trials = _trial_stats(
        [metrics["sharpe"] for metrics in validation_metrics.values()],
        validation_paths,
    )
    all_trials = _combine_trial_stats(optimizer_trials, family_trials)
    selected = max(
        validation_metrics, key=lambda name: validation_metrics[name]["sharpe"]
    )

    test_metrics = {"default_production": evaluate(base_test, DEFAULT_W)}
    hypotheses = {
        name: {
            "validation_sharpe": round(validation_metrics[name]["sharpe"], 3),
            "selected_on_validation": name == selected,
            "test_status": "sealed_not_selected",
            "adopt": False,
        }
        for name in validation_specs
        if name != "default_production"
    }
    if selected == "default_production":
        selected_result = {
            "selected_on_validation": True,
            "test_status": "default_selected_no_candidate_test",
            "adopt": False,
        }
    else:
        test_specs: dict[str, tuple[list[Frame], np.ndarray]] = {
            "H2_rank": (
                _transform_cols(base_test, list(range(n_production)), "rank"),
                DEFAULT_W,
            ),
            "H3_zscore": (
                _transform_cols(base_test, list(range(n_production)), "zscore"),
                DEFAULT_W,
            ),
            "H4H5_quality_lowvol": (fac_test, fac_cands[fac_best]),
        }
        selected_frames, selected_weights = test_specs[selected]
        selected_result = _oos_gate(
            test_metrics["default_production"]["sharpe"],
            selected_frames,
            selected_weights,
            all_trials,
            evidence_safe=evidence_safe,
        )
        selected_result["test_status"] = "opened_after_validation_selection"
        test_metrics[selected] = evaluate(selected_frames, selected_weights)
        hypotheses[selected].update(selected_result)
    hypotheses["H4H5_quality_lowvol"]["best_weight_variant"] = fac_best
    adopted = (
        [selected]
        if selected != "default_production" and selected_result.get("adopt")
        else []
    )
    base_sr = test_metrics["default_production"]["sharpe"]
    rationale = (
        f"VALIDATION selected {selected}; untouched TEST production Sharpe {base_sr:.2f}. "
        f"Only the selected family was opened; margin≥{SHARPE_MARGIN}, DSR≥{DSR_MIN}, "
        f"PIT-universe-safe={evidence_safe}. "
        f"Adopted: {adopted or 'none → candidates stay observability'}."
    )
    result = {
        "experiment": "factor_engineering",
        "n_frames": len(base_frames),
        "production_factor_count": n_production,
        "engineered_factor_count": len(FACTOR_IDS),
        "validation_period": _frame_period(base_validation),
        "test_period": _frame_period(base_test),
        "baseline_production_sharpe": round(base_sr, 3),
        "selected_on_validation": selected,
        "hypotheses": hypotheses,
        "adopted": adopted,
        "universe": universe_audit,
        "evidence_safe": evidence_safe,
        "rationale": rationale,
    }

    from datetime import datetime

    from app.modules.backtest.models import CalibrationRun
    from app.modules.backtest.repository import save_calibration_run

    await save_calibration_run(CalibrationRun(
        created_at=datetime.now(UTC),
        experiment="factor_engineering",
        full_period=result["test_period"],
        train_period=_frame_period(base_train),
        validation_period=result["validation_period"],
        test_period=result["test_period"],
        n_frames=result["n_frames"],
        weights={},
        train_metrics={},
        validation_metrics=validation_metrics,
        test_metrics=test_metrics,
        walk_forward=[],
        decision={
            "adopted": adopted,
            "rationale": rationale,
            "hypotheses": hypotheses,
            "universe": universe_audit,
            "evidence_safe": evidence_safe,
        },
    ))
    return result


async def run_calibration_briefing_rest() -> dict:
    """Re-test H8 sector-neutral scoring; H6 is production and H7 is retired."""
    await init_db()
    universe_audit, evidence_safe = await _point_in_time_evidence()
    base_frames = await precompute_frames()
    base_train, base_validation, base_test = split_train_validation_test(base_frames)
    base_validation_sr = evaluate(base_validation, DEFAULT_W)["sharpe"]
    base_sr = evaluate(base_test, DEFAULT_W)["sharpe"]
    mom_col = ALGO_IDS.index("momentum_12_1")
    h8_validation_frames = _sector_neutral_rank(base_validation, mom_col)
    h8_validation_sr = evaluate(h8_validation_frames, DEFAULT_W)["sharpe"]
    selected = (
        "H8_sector_neutral"
        if h8_validation_sr > base_validation_sr
        else "default_production"
    )
    base_validation_path, _ = _period_returns(
        base_validation,
        DEFAULT_W,
        settings.backtest_top_n,
        settings.backtest_sector_cap,
    )
    h8_validation_path, _ = _period_returns(
        h8_validation_frames,
        DEFAULT_W,
        settings.backtest_top_n,
        settings.backtest_sector_cap,
    )
    trials = _trial_stats(
        [base_validation_sr, h8_validation_sr],
        [base_validation_path, h8_validation_path],
    )
    h8 = {
        "validation_sharpe": round(h8_validation_sr, 3),
        "selected_on_validation": selected == "H8_sector_neutral",
        "test_status": "sealed_not_selected",
        "adopt": False,
    }
    test_metrics = {"default_production": evaluate(base_test, DEFAULT_W)}
    if selected == "H8_sector_neutral":
        h8_test_frames = _sector_neutral_rank(base_test, mom_col)
        h8.update(
            _oos_gate(
                base_sr,
                h8_test_frames,
                DEFAULT_W,
                trials,
                evidence_safe=evidence_safe,
            )
        )
        h8["test_status"] = "opened_after_validation_selection"
        test_metrics["H8_sector_neutral"] = evaluate(h8_test_frames, DEFAULT_W)
    adopted = ["H8_sector_neutral"] if h8["adopt"] else []
    rationale = (
        f"VALIDATION selected {selected} (H8 {h8_validation_sr:.2f} vs production "
        f"{base_validation_sr:.2f}); TEST was opened only if H8 won selection. "
        f"PIT-universe-safe={evidence_safe}. "
        f"Adopted: {adopted or 'none → all stay observability'}."
    )
    result = {
        "experiment": "sector_neutral",
        "n_frames": len(base_frames),
        "validation_period": _frame_period(base_validation),
        "test_period": _frame_period(base_test),
        "baseline_production_sharpe": round(base_sr, 3),
        "selected_on_validation": selected,
        "hypotheses": {"H8_sector_neutral": h8},
        "adopted": adopted,
        "retired": {
            "H7_turnover_hysteresis": (
                "retired: monthly Frame returns contain stop/PPF state and exact costs; "
                "that state cannot be inverted into a carry-position return"
            )
        },
        "universe": universe_audit,
        "evidence_safe": evidence_safe,
        "rationale": rationale,
    }

    from datetime import datetime

    from app.modules.backtest.models import CalibrationRun
    from app.modules.backtest.repository import save_calibration_run

    await save_calibration_run(CalibrationRun(
        created_at=datetime.now(UTC),
        experiment="sector_neutral",
        full_period=result["test_period"],
        train_period=_frame_period(base_train),
        validation_period=result["validation_period"],
        test_period=result["test_period"],
        n_frames=result["n_frames"],
        weights={},
        train_metrics={},
        validation_metrics={
            "default_production": {"sharpe": base_validation_sr},
            "H8_sector_neutral": {"sharpe": h8_validation_sr},
        },
        test_metrics=test_metrics,
        walk_forward=[],
        decision={
            "adopted": adopted,
            "rationale": rationale,
            "hypotheses": result["hypotheses"],
            "retired": result["retired"],
            "universe": universe_audit,
            "evidence_safe": evidence_safe,
        },
    ))
    return result
