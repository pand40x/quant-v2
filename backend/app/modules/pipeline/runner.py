"""The signal pipeline — per-symbol algos -> cross-sectional momentum rank ->
combine (missing_as_zero) -> veto ladder -> label -> sizing -> health.

Deterministic: every ranking/ordering tie-breaks on (value, symbol).
"""
from __future__ import annotations

from app.core.config import settings
from app.domain.enums import Label, Regime
from app.domain.labels import score_to_label
from app.domain.types import ScoredSymbol
from app.modules.algorithms.base import SymbolContext
from app.modules.algorithms.regime import classify_regime
from app.modules.algorithms.registry import BY_ID
from app.modules.health.engine import compute_health
from app.modules.strategy.risk_adjustments import apply_atr_score_penalty
from app.modules.strategy.combiners import combine_missing_as_zero
from app.modules.strategy.config import StrategyConfig

MOMENTUM_ID = "momentum_12_1"
VALUE_ID = "value_composite"
RESIDUAL_ID = "residual_momentum"


def _xs_percentile(pairs: list[tuple[float, str]]) -> dict[str, float]:
    """Cross-sectional percentile (0-100), deterministic (value, symbol) tie-break."""
    ordered = sorted(pairs, key=lambda t: (t[0], t[1]))
    n = len(ordered)
    return {sym: (100.0 * i / (n - 1) if n > 1 else 50.0) for i, (_, sym) in enumerate(ordered)}


def _safe_ret(close, n: int) -> float | None:
    """Simple n-bar price return close[-1]/close[-1-n] − 1; None on data gap.
    Feeds the Signal Tower card change band (1g/5g/1ay)."""
    if close is None or len(close) <= n:
        return None
    prev = float(close.iloc[-(n + 1)])
    if prev <= 0:
        return None
    return round(float(close.iloc[-1]) / prev - 1.0, 4)


def _health(ctx: SymbolContext) -> dict | None:
    """Advanced 6-component position-health composite (modules/health).
    Best-effort — never breaks a signal."""
    try:
        return compute_health(
            ctx.prices, ctx.benchmark, green=settings.health_green, red=settings.health_red
        )
    except Exception:  # noqa: BLE001
        return None


def _suggest_size(label: str, atr_pct: float | None, regime: Regime) -> float:
    base = {"STRONG_BUY": 0.06, "BUY": 0.04}.get(label, 0.0)
    if base == 0.0:
        return 0.0
    if atr_pct is not None and atr_pct > 4:
        base *= 0.7
    if regime == Regime.BEAR:
        base *= 0.7
    elif regime == Regime.PANIC:
        base *= 0.5
    return round(min(base, settings.max_position_pct), 4)


def run_strategy(contexts: list[SymbolContext], config: StrategyConfig) -> list[ScoredSymbol]:
    regime = classify_regime(
        contexts[0].benchmark if contexts else None,
        contexts[0].fx if contexts else None,
    )

    results: dict[str, ScoredSymbol] = {}
    raw_scores: dict[str, dict[str, float]] = {}  # symbol -> {algo_id: score}
    momentum_raw: list[tuple[float, str]] = []

    all_algo_ids = list(config.scoring_algos) + list(config.observability_algos)

    # --- Phase 1: per-symbol algorithms ---
    for ctx in contexts:
        ss = ScoredSymbol(symbol=ctx.symbol, sector=ctx.sector, regime=regime.value)
        close_px = ctx.prices["close"]
        ss.last_price = float(close_px.iloc[-1])
        ss.return_1d = _safe_ret(close_px, 1)
        ss.return_5d = _safe_ret(close_px, 5)
        ss.return_1m = _safe_ret(close_px, 21)
        scores: dict[str, float] = {}
        for algo_id in all_algo_ids:
            algo = BY_ID.get(algo_id)
            if algo is None:
                continue
            res = algo.compute(ctx)
            ss.features.update(res.features)
            if res.score is not None:
                scores[algo_id] = res.score
        # stop/target from vol_filter features
        ss.stop_loss = ss.features.get("stop_loss")
        ss.take_profit = ss.features.get("take_profit")
        raw_scores[ctx.symbol] = scores
        if MOMENTUM_ID in scores:
            # Rank the RAW 12-1 return, not the clipped 0-100 score: every
            # stock past +50%/12m clips to exactly 100, and rank ties break
            # alphabetically — on TRY-nominal BIST that block is large, so
            # the top of the heaviest factor would sort by ticker name.
            momentum_raw.append((ss.features.get("mom_12_1", scores[MOMENTUM_ID]), ctx.symbol))
        results[ctx.symbol] = ss

    # --- Phase 2: cross-sectional rank (replace absolute score with percentile) ---
    # momentum_12_1 (single signal) and value_composite (avg of E/P & B/P ranks).
    for sym, pct in _xs_percentile(momentum_raw).items():
        raw_scores[sym][MOMENTUM_ID] = pct

    val_syms = [s for s in raw_scores if VALUE_ID in raw_scores[s]]
    if val_syms:
        ep_rank = _xs_percentile(
            [(results[s].features["val_ep"], s) for s in val_syms if "val_ep" in results[s].features]
        )
        bp_rank = _xs_percentile(
            [(results[s].features["val_bp"], s) for s in val_syms if "val_bp" in results[s].features]
        )
        for s in val_syms:
            parts = [r[s] for r in (ep_rank, bp_rank) if s in r]
            if parts:
                raw_scores[s][VALUE_ID] = sum(parts) / len(parts)

    # residual_momentum: single-signal cross-sectional percentile on the RAW
    # residual — the 0-100 score clips at |z|=2, and the clipped tail is
    # exactly where ranking matters (same defect class as momentum above).
    res_syms = [s for s in raw_scores if RESIDUAL_ID in raw_scores[s]]
    if res_syms:
        res_rank = _xs_percentile([
            (results[s].features.get("resid_mom_12_1", raw_scores[s][RESIDUAL_ID]), s)
            for s in res_syms
        ])
        for s in res_syms:
            raw_scores[s][RESIDUAL_ID] = res_rank[s]

    # --- Phase 3: combine + veto + label + sizing + health ---
    weights = config.weights
    for ctx in contexts:
        ss = results[ctx.symbol]
        scores = raw_scores[ctx.symbol]
        scoring_only = {k: v for k, v in scores.items() if k in weights}
        combined = combine_missing_as_zero(scoring_only, weights)
        ss.scores = dict(scores)
        if combined is None:
            ss.combined_score = None
            ss.label = Label.AVOID.value
            results[ctx.symbol] = ss
            continue

        # veto ladder — caps sit below the STRONG_BUY threshold (49.99 < 50)
        reasons: list[str] = []
        atr_pct = ss.features.get("atr_pct")
        adjusted = apply_atr_score_penalty(combined, atr_pct)
        if adjusted < combined:
            combined = adjusted
            reasons.append("atr_score_penalty")
        if regime == Regime.PANIC and settings.veto_panic_cap < combined:
            combined = settings.veto_panic_cap
            reasons.append("panic_regime")
        if (
            atr_pct is not None
            and atr_pct > settings.high_vol_atr_pct
            and settings.veto_high_vol_cap < combined
        ):
            combined = settings.veto_high_vol_cap
            reasons.append("high_volatility")
        if (
            config.bear_regime_cap is not None
            and regime == Regime.BEAR
            and config.bear_regime_cap < combined
        ):
            combined = config.bear_regime_cap
            reasons.append("bear_regime")

        ss.combined_score = round(combined, 2)
        ss.regime = regime.value
        ss.veto_reasons = reasons
        label = score_to_label(combined)
        ss.label = label.value
        ss.suggested_position_pct = _suggest_size(label.value, atr_pct, regime)
        ss.health = _health(ctx)
        results[ctx.symbol] = ss

    # deterministic ordering by (-combined, symbol)
    ordered = sorted(
        results.values(),
        key=lambda s: (-(s.combined_score if s.combined_score is not None else -1), s.symbol),
    )
    return ordered
