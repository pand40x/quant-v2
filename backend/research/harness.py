"""Research backtest harness — the backbone for the engine-upgrade project.

Goals (vs. the production engine, which stays untouched until proven changes ship):
  * Faithfully reproduce `run_standard_backtest` numbers for the baseline.
  * Surface the FULL metric suite the task ranks: profit factor, Sharpe, Sortino,
    Calmar, max drawdown, win rate, expectancy, trade count — at the trade level.
  * Precompute rich monthly frames ONCE (per-symbol scores + entry/exit + the
    intramonth daily adjusted path + realized vol + liquidity), then replay
    thousands of parameter/cost/risk variants in milliseconds.
  * Be look-ahead safe: scoring at t uses only bars <= t; the holding path is the
    real future window t -> t_next (that is the realized outcome, not a leak).

Run from backend/:  uv run python -m research.harness validate
"""
from __future__ import annotations

import pickle
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
import pandas as pd

from app.core.config import settings
from app.core.db import init_db
from app.modules.backtest.calibration import ALGO_IDS, DEFAULT_W
from app.modules.backtest.engine import _price_at, _rebalance_dates
from app.modules.backtest.metrics import (
    beta_alpha,
    metrics_from_monthly,
    sortino_calmar,
    trade_stats,
)
from app.modules.market_data.repository import BENCHMARK
from app.modules.pipeline.engine import load_full_panel, run_at
from app.modules.strategy.risk_adjustments import inverse_vol_weights

CACHE = Path(__file__).resolve().parent / "_frames_cache.pkl"
ALGO_INDEX = {a: i for i, a in enumerate(ALGO_IDS)}


# --------------------------------------------------------------------------- #
# Rich monthly frame                                                          #
# --------------------------------------------------------------------------- #
@dataclass(slots=True)
class RichFrame:
    date: pd.Timestamp
    next_date: pd.Timestamp
    regime: str
    symbols: tuple[str, ...]
    scores: np.ndarray          # [n, n_algos] post-rank scores, NaN where missing
    atr_pct: np.ndarray         # [n]
    realized_vol: np.ndarray    # [n] realized_vol_120d (for inverse-vol sizing)
    sector_codes: np.ndarray    # [n] int
    symbol_codes: np.ndarray    # [n] int (alphabetical → deterministic tie-break)
    entry: np.ndarray           # [n] adj_close at t
    exit: np.ndarray            # [n] adj_close at t_next
    adv_try: np.ndarray         # [n] median daily TRY turnover over the prior ~60 bars
    path_low: list              # [n] np.array adj low over (t, t_next] for stop sim
    path_close: list            # [n] np.array adj close over (t, t_next]
    bench_ret: float


def _adv_try(df: pd.DataFrame, at: pd.Timestamp, lookback: int = 60) -> float:
    w = df[df.index <= at].tail(lookback)
    if w.empty:
        return float("nan")
    turnover = (w["close"] * w["volume"]).to_numpy()
    return float(np.nanmedian(turnover)) if len(turnover) else float("nan")


def _adj_path(df: pd.DataFrame, t: pd.Timestamp, t_next: pd.Timestamp) -> tuple[np.ndarray, np.ndarray]:
    """Adjusted (low, close) path over the holding window (t, t_next].

    Corporate-action adjustment factor f = adj_close/close is applied to the raw low
    so an intramonth stop is checked on a continuous, split-safe series.
    """
    w = df[(df.index > t) & (df.index <= t_next)]
    if w.empty:
        return np.array([]), np.array([])
    factor = (w["adj_close"] / w["close"]).to_numpy()
    adj_low = w["low"].to_numpy() * factor
    adj_close = w["adj_close"].to_numpy()
    return adj_low, adj_close


async def build_rich_frames(years: float | None = None) -> list[RichFrame]:
    panel, sector_of, candidates = await load_full_panel()
    bench = panel[BENCHMARK]
    end = bench.index.max()
    start = bench.index.min() + pd.DateOffset(months=15)  # factors need ~14mo lookback
    if years:
        start = max(start, end - pd.DateOffset(years=years))
    rebal = _rebalance_dates(bench.index, start, end)

    frames: list[RichFrame] = []
    for i in range(len(rebal) - 1):
        t, t_next = rebal[i], rebal[i + 1]
        scored = run_at(panel, sector_of, candidates, t)
        if not scored:
            continue
        regime = scored[0].regime or "UNKNOWN"
        rows, atr, rv, secs, syms = [], [], [], [], []
        entry_l, exit_l, adv_l, plow_l, pclose_l = [], [], [], [], []
        for ss in scored:
            df = panel.get(ss.symbol)
            if df is None:
                continue
            e = _price_at(df, t)
            x = _price_at(df, t_next)
            if not (e and x and e > 0):
                continue
            rows.append([ss.scores.get(a, np.nan) for a in ALGO_IDS])
            atr.append(ss.features.get("atr_pct", np.nan))
            rv.append(ss.features.get("realized_vol_120d", np.nan))
            secs.append(ss.sector or "?")
            syms.append(ss.symbol)
            entry_l.append(e)
            exit_l.append(x)
            adv_l.append(_adv_try(df, t))
            lo, cl = _adj_path(df, t, t_next)
            plow_l.append(lo)
            pclose_l.append(cl)
        if not syms:
            continue
        sec_codes = np.unique(secs, return_inverse=True)[1]
        sym_codes = np.argsort(np.argsort(np.array(syms)))
        b_e, b_x = _price_at(bench, t), _price_at(bench, t_next)
        b_ret = (b_x / b_e - 1.0) if b_e and b_x else 0.0
        frames.append(
            RichFrame(
                date=t, next_date=t_next, regime=regime, symbols=tuple(syms),
                scores=np.array(rows, dtype=float), atr_pct=np.array(atr, dtype=float),
                realized_vol=np.array(rv, dtype=float), sector_codes=sec_codes,
                symbol_codes=sym_codes, entry=np.array(entry_l, dtype=float),
                exit=np.array(exit_l, dtype=float), adv_try=np.array(adv_l, dtype=float),
                path_low=plow_l, path_close=pclose_l, bench_ret=b_ret,
            )
        )
    return frames


async def get_frames(rebuild: bool = False) -> list[RichFrame]:
    if CACHE.exists() and not rebuild:
        with open(CACHE, "rb") as fh:
            return pickle.load(fh)
    await init_db()
    frames = await build_rich_frames(years=None)
    with open(CACHE, "wb") as fh:
        pickle.dump(frames, fh)
    return frames


# --------------------------------------------------------------------------- #
# Cost model                                                                   #
# --------------------------------------------------------------------------- #
@dataclass(frozen=True, slots=True)
class CostModel:
    """Round-trip cost in return space. Production baseline = 10 bps/side, nothing else.

    Realistic BIST equity costs (Phase 2): brokerage commission a few bps/side, BSMV
    5% on the commission (equity trades themselves are BSMV-exempt), plus liquidity
    slippage that grows with trade size / ADV. Stamp duty: none on equities.
    """
    slippage_bps_per_side: float = 10.0
    commission_bps_per_side: float = 0.0
    bsmv_rate: float = 0.0                 # applied to commission only
    liq_impact_coef: float = 0.0           # extra slippage bps = coef * (trade_try / adv_try) * 1e4
    liq_cap_bps: float = 0.0               # cap on the liquidity term, per side
    portfolio_try: float = 1_000_000.0     # notional, for liquidity sizing

    def round_trip(self, weight: float, adv_try: float) -> float:
        """Round-trip cost as a return drag for a position held at `weight`."""
        base = self.slippage_bps_per_side + self.commission_bps_per_side * (1.0 + self.bsmv_rate)
        liq = 0.0
        if self.liq_impact_coef > 0 and adv_try and adv_try > 0 and not np.isnan(adv_try):
            trade_try = self.portfolio_try * weight
            liq = self.liq_impact_coef * (trade_try / adv_try) * 1e4
            if self.liq_cap_bps > 0:
                liq = min(liq, self.liq_cap_bps)
        return 2.0 * (base + liq) / 10_000.0


BASELINE_COST = CostModel(slippage_bps_per_side=settings.backtest_slippage_bps)


# --------------------------------------------------------------------------- #
# Strategy parameters + risk overlays                                         #
# --------------------------------------------------------------------------- #
@dataclass(frozen=True, slots=True)
class Params:
    top_n: int = settings.backtest_top_n
    cap: int = settings.backtest_sector_cap
    buy_threshold: float = settings.label_buy
    weights: tuple[float, ...] = tuple(float(x) for x in DEFAULT_W)
    position_sizing: str = settings.position_sizing          # "equal" | "inverse_vol"
    atr_penalty_above: float = settings.atr_score_penalty_above
    atr_penalty_per_pct: float = settings.atr_score_penalty_per_pct
    # ---- risk overlays (all OFF by default → faithful baseline) ----
    stop_loss_pct: float | None = None        # intramonth hard stop on adj low
    trail_stop_pct: float | None = None        # intramonth trailing stop from peak
    regime_exposure: dict = field(default_factory=dict)  # regime -> gross exposure (0..1)
    vol_target_annual: float | None = None     # scale exposure to hit this monthly→ann vol
    vol_taper: bool = False                     # taper exposure on median-ATR spikes
    max_exposure: float = 1.0
    # ---- selection / sizing refinements ----
    confirm_floor: int | None = None           # require >=N of 4 core factors non-NaN & >=50
    single_name_cap: float | None = None        # cap any normalized weight at this fraction
    hysteresis_k: int | None = None             # retain incumbents within top-(N+K)
    hysteresis_exit_floor: float = 30.0         # ...while combined >= this
    trade_cost_on_turnover: bool = False        # charge cost only on actually-traded notional


# core trend columns for the confirmation floor (ALGO_IDS order)
_CORE_COLS = [ALGO_INDEX[a] for a in
              ("momentum_12_1", "trend_leaders", "fifty_two_week", "residual_momentum")
              if a in ALGO_INDEX]


def _combined(frame: RichFrame, w: np.ndarray, p: Params) -> np.ndarray:
    denom = w.sum()
    sf = np.where(np.isnan(frame.scores), 0.0, frame.scores)
    combined = (sf * w).sum(axis=1) / denom
    if p.atr_penalty_per_pct > 0:
        atr = np.where(np.isnan(frame.atr_pct), p.atr_penalty_above, frame.atr_pct)
        combined = combined - np.maximum(0.0, atr - p.atr_penalty_above) * p.atr_penalty_per_pct
    capv = np.full(combined.shape, 100.0)
    if frame.regime == "PANIC":
        capv = np.minimum(capv, settings.veto_panic_cap)
    if frame.regime == "BEAR":
        capv = np.minimum(capv, settings.veto_bear_cap)
    high_vol = (~np.isnan(frame.atr_pct)) & (frame.atr_pct > settings.high_vol_atr_pct)
    capv = np.where(high_vol, np.minimum(capv, settings.veto_high_vol_cap), capv)
    return np.minimum(combined, capv)


def _confirm_mask(frame: RichFrame, p: Params) -> np.ndarray | None:
    if p.confirm_floor is None or not _CORE_COLS:
        return None
    core = frame.scores[:, _CORE_COLS]
    return (np.nan_to_num(core, nan=-1.0) >= 50.0).sum(axis=1) >= p.confirm_floor


def _select(frame: RichFrame, combined: np.ndarray, p: Params) -> list[int]:
    mask = _confirm_mask(frame, p)
    if mask is not None:
        combined = np.where(mask, combined, -1e9)
    order = np.lexsort((frame.symbol_codes, -combined))
    picks: list[int] = []
    per_sector: dict[int, int] = {}
    for idx in order:
        if combined[idx] < p.buy_threshold:
            break
        sec = int(frame.sector_codes[idx])
        if per_sector.get(sec, 0) >= p.cap:
            continue
        picks.append(int(idx))
        per_sector[sec] = per_sector.get(sec, 0) + 1
        if len(picks) >= p.top_n:
            break
    if len(picks) < p.top_n:
        chosen = set(picks)
        for idx in order:
            if int(idx) in chosen or combined[idx] < p.buy_threshold:
                continue
            picks.append(int(idx))
            if len(picks) >= p.top_n:
                break
    return picks[: p.top_n]


def _exit_with_stop(frame: RichFrame, idx: int, p: Params) -> tuple[float, bool]:
    """Realized exit price for pick `idx`, applying an intramonth stop if configured.

    Hard stop: first day adj_low <= entry*(1-stop). Trailing stop: first day adj_low
    falls trail% below the running peak of adj_close. Fill at the stop level (a
    realistic, slightly conservative assumption for a personal book at BIST liquidity).
    """
    entry = frame.entry[idx]
    base_exit = frame.exit[idx]
    if p.stop_loss_pct is None and p.trail_stop_pct is None:
        return base_exit, False
    lows = frame.path_low[idx]
    closes = frame.path_close[idx]
    if lows is None or len(lows) == 0:
        return base_exit, False
    if p.stop_loss_pct is not None:
        level = entry * (1.0 - p.stop_loss_pct)
        hit = np.where(lows <= level)[0]
        if len(hit):
            k = int(hit[0])
            # Conservative gap-through fill: if the day closed BELOW the stop (a
            # gap-down / limit-down / post-halt reopen, as in the Feb-2023 quake),
            # fill at that close, not the unreachable stop level.
            return min(level, float(closes[k])), True
    if p.trail_stop_pct is not None:
        peak = entry
        for k in range(len(lows)):
            stop_level = peak * (1.0 - p.trail_stop_pct)
            if lows[k] <= stop_level:
                return min(stop_level, float(closes[k])), True
            peak = max(peak, closes[k])
    return base_exit, False


@dataclass(slots=True)
class Trade:
    date: pd.Timestamp
    symbol: str
    regime: str
    gross: float
    net: float
    weight: float
    sector: int
    stopped: bool


@dataclass(slots=True)
class Result:
    monthly: list[float]
    bench_monthly: list[float]
    trades: list[Trade]
    metrics: dict
    equity_curve: list[float]


def replay(frames: list[RichFrame], p: Params, cost: CostModel = BASELINE_COST) -> Result:
    w = np.asarray(p.weights, dtype=float)
    monthly: list[float] = []
    bench_monthly: list[float] = []
    trades: list[Trade] = []
    equity = 1.0
    curve = [1.0]
    recent: list[float] = []  # for vol targeting

    for f in frames:
        combined = _combined(f, w, p)
        picks = _select(f, combined, p)

        rets, vols, advs, idxs, stops, sc = [], [], [], [], [], []
        for idx in picks:
            entry = f.entry[idx]
            exit_, stopped = _exit_with_stop(f, idx, p)
            if entry and entry > 0 and exit_ and exit_ > 0:
                rets.append(exit_ / entry - 1.0)
                vols.append(f.realized_vol[idx] if not np.isnan(f.realized_vol[idx]) else None)
                advs.append(f.adv_try[idx])
                idxs.append(idx)
                stops.append(stopped)
                sc.append(float(combined[idx]))

        if not rets:
            period_ret = 0.0
            weights_used: list[float] = []
        else:
            iv = np.asarray(inverse_vol_weights(vols))
            if p.position_sizing == "inverse_vol":
                w_arr = iv
            elif p.position_sizing == "score":
                w_arr = np.maximum(0.5, np.asarray(sc) - p.buy_threshold + 1.0)
            elif p.position_sizing == "score_invvol":
                w_arr = np.maximum(0.5, np.asarray(sc) - p.buy_threshold + 1.0) * iv
            elif p.position_sizing == "conviction":
                # rank-tier units (robust to flat-decile scores) × inverse-vol
                tiers = np.array([1.5 if r < 3 else (1.0 if r < 8 else 0.6) for r in range(len(rets))])
                w_arr = tiers * iv
            elif p.position_sizing == "invvol_cluster":
                # correlation-aware: haircut by 1/sqrt(sector cluster size)
                secs = np.array([int(f.sector_codes[i]) for i in idxs])
                _, inv = np.unique(secs, return_inverse=True)
                sizes = np.bincount(inv)[inv]
                w_arr = iv / np.sqrt(sizes)
            else:
                w_arr = np.ones(len(rets))
            w_arr = w_arr / w_arr.sum()
            if p.single_name_cap is not None:
                for _ in range(8):
                    over = w_arr > p.single_name_cap
                    if not over.any():
                        break
                    excess = (w_arr[over] - p.single_name_cap).sum()
                    w_arr = np.where(over, p.single_name_cap, w_arr)
                    room = ~over
                    if room.any():
                        w_arr[room] += excess * w_arr[room] / w_arr[room].sum()
            weights_used = w_arr.tolist()
            # exposure scaling (regime de-risk / vol target). Un-allocated weight = cash.
            exposure = p.max_exposure
            if f.regime in p.regime_exposure:
                exposure = min(exposure, float(p.regime_exposure[f.regime]))
            if p.vol_taper:
                med_atr = float(np.nanmedian(f.atr_pct)) if np.isfinite(np.nanmedian(f.atr_pct)) else 0.045
                exposure = min(exposure, float(np.clip(1.0 - 3.0 * (med_atr - 0.045), 0.5, 1.0)))
            if p.vol_target_annual is not None and len(recent) >= 6:
                realized = float(np.std(recent[-12:], ddof=1)) * np.sqrt(12)
                if realized > 0:
                    exposure = min(exposure, p.vol_target_annual / realized)
            exposure = max(0.0, min(1.0, exposure))

            net_rets = []
            for r, wt, adv, idx, st in zip(rets, weights_used, advs, idxs, stops, strict=True):
                eff_w = wt * exposure
                net = r - cost.round_trip(eff_w, adv)
                net_rets.append(net)
                trades.append(Trade(
                    date=f.date, symbol=f.symbols[idx], regime=f.regime,
                    gross=r, net=net, weight=eff_w, sector=int(f.sector_codes[idx]), stopped=st,
                ))
            period_ret = sum(wt * exposure * nr for wt, nr in zip(weights_used, net_rets, strict=True))

        equity *= 1.0 + period_ret
        monthly.append(period_ret)
        bench_monthly.append(f.bench_ret)
        recent.append(period_ret)
        curve.append(equity)

    years = (frames[-1].next_date - frames[0].date).days / 365.25 if frames else 1.0
    metrics = full_metrics(monthly, bench_monthly, [t.net for t in trades], years)
    return Result(monthly, bench_monthly, trades, metrics, curve)


def full_metrics(monthly: list[float], bench_monthly: list[float],
                 trade_returns: list[float], years: float) -> dict:
    m = metrics_from_monthly(monthly, years)
    m.update(sortino_calmar(monthly, years))
    m.update(beta_alpha(monthly, bench_monthly))
    bm = metrics_from_monthly(bench_monthly, years)
    m["excess_cagr"] = round(m["cagr"] - bm["cagr"], 4)
    m["benchmark_cagr"] = bm["cagr"]
    m["benchmark_sharpe"] = bm["sharpe"]
    m["benchmark_max_drawdown"] = bm["max_drawdown"]
    excess = [p - b for p, b in zip(monthly, bench_monthly, strict=False)]
    m["beat_rate"] = round(float(np.mean([1.0 if x > 0 else 0.0 for x in excess])), 3) if excess else 0.0
    ts = trade_stats(trade_returns)
    m.update({f"trade_{k}": v for k, v in ts.items()})
    return m


# --------------------------------------------------------------------------- #
# CLI: validate harness reproduces production                                  #
# --------------------------------------------------------------------------- #
def _print_metrics(label: str, m: dict) -> None:
    print(f"\n=== {label} ===")
    keys = ["cagr", "sharpe", "sortino", "calmar", "max_drawdown", "vol_annual",
            "win_rate", "excess_cagr", "beta", "alpha_annual",
            "trade_profit_factor", "trade_win_rate", "trade_expectancy",
            "trade_payoff_ratio", "trade_n_trades", "trade_avg_win", "trade_avg_loss"]
    for k in keys:
        if k in m:
            print(f"  {k:24s} {m[k]}")


async def _validate() -> None:
    frames = await get_frames(rebuild=True)
    print(f"frames: {len(frames)}  window: {frames[0].date.date()} → {frames[-1].next_date.date()}")
    # 3-year window to match the production standard backtest exactly.
    end = frames[-1].next_date
    start = end - pd.DateOffset(years=settings.backtest_years)
    win = [f for f in frames if f.date >= start]
    res = replay(win, Params(), BASELINE_COST)
    _print_metrics("BASELINE (research harness, 3yr, inverse_vol)", res.metrics)
    print("\nProduction engine reported: cagr 0.9115 sharpe 2.335 max_dd -0.1531 win 0.75")


if __name__ == "__main__":
    import asyncio
    cmd = sys.argv[1] if len(sys.argv) > 1 else "validate"
    if cmd == "validate":
        asyncio.run(_validate())
