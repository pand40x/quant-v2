"""The signal pipeline — per-symbol algos -> cross-sectional momentum rank ->
combine (missing_as_zero) -> veto ladder -> label -> sizing -> health.

Deterministic: every ranking/ordering tie-breaks on (value, symbol).
"""
from __future__ import annotations

import math

from app.core.config import settings
from app.domain.enums import Label, Regime
from app.domain.labels import score_to_label
from app.domain.types import ScoredSymbol
from app.modules.algorithms.base import SymbolContext
from app.modules.algorithms.regime import classify_regime
from app.modules.algorithms.registry import BY_ID
from app.modules.health.engine import compute_health
from app.modules.strategy.combiners import combine_missing_as_zero
from app.modules.strategy.config import StrategyConfig
from app.modules.strategy.risk_adjustments import apply_atr_score_penalty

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


def _compute_symbol(
    ctx: SymbolContext,
    regime: Regime,
    algo_ids: list[str],
) -> tuple[ScoredSymbol, dict[str, float], tuple[float, str] | None]:
    scored = ScoredSymbol(symbol=ctx.symbol, sector=ctx.sector, regime=regime.value)
    close = ctx.prices["close"]
    scored.last_price = float(close.iloc[-1])
    scored.return_1d = _safe_ret(close, 1)
    scored.return_5d = _safe_ret(close, 5)
    scored.return_1m = _safe_ret(close, 21)

    scores: dict[str, float] = {}
    for algo_id in algo_ids:
        algorithm = BY_ID.get(algo_id)
        if algorithm is None:
            continue
        result = algorithm.compute(ctx)
        scored.features.update(result.features)
        if result.score is not None and math.isfinite(result.score):
            scores[algo_id] = min(100.0, max(0.0, float(result.score)))

    scored.stop_loss = scored.features.get("stop_loss")
    scored.take_profit = scored.features.get("take_profit")
    momentum_pair = None
    if MOMENTUM_ID in scores:
        momentum_pair = (
            scored.features.get("mom_12_1", scores[MOMENTUM_ID]),
            ctx.symbol,
        )
    return scored, scores, momentum_pair


def _rank_cross_sectional(
    results: dict[str, ScoredSymbol],
    raw_scores: dict[str, dict[str, float]],
    momentum_raw: list[tuple[float, str]],
) -> None:
    """Replace clipped absolute factor scores with deterministic raw-feature ranks."""
    for symbol, percentile in _xs_percentile(momentum_raw).items():
        raw_scores[symbol][MOMENTUM_ID] = percentile
        results[symbol].features["mom_xs_rank"] = percentile

    value_symbols = [symbol for symbol in raw_scores if VALUE_ID in raw_scores[symbol]]
    if value_symbols:
        ep_rank = _xs_percentile(
            [
                (results[symbol].features["val_ep"], symbol)
                for symbol in value_symbols
                if "val_ep" in results[symbol].features
            ]
        )
        bp_rank = _xs_percentile(
            [
                (results[symbol].features["val_bp"], symbol)
                for symbol in value_symbols
                if "val_bp" in results[symbol].features
            ]
        )
        for symbol in value_symbols:
            parts = [rank[symbol] for rank in (ep_rank, bp_rank) if symbol in rank]
            if parts:
                raw_scores[symbol][VALUE_ID] = sum(parts) / len(parts)

    residual_symbols = [
        symbol for symbol in raw_scores if RESIDUAL_ID in raw_scores[symbol]
    ]
    if residual_symbols:
        residual_rank = _xs_percentile(
            [
                (
                    results[symbol].features.get(
                        "resid_mom_12_1", raw_scores[symbol][RESIDUAL_ID]
                    ),
                    symbol,
                )
                for symbol in residual_symbols
            ]
        )
        for symbol in residual_symbols:
            raw_scores[symbol][RESIDUAL_ID] = residual_rank[symbol]


def _apply_vetoes(
    combined: float,
    atr_pct: float | None,
    regime: Regime,
    config: StrategyConfig,
) -> tuple[float, list[str]]:
    reasons: list[str] = []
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
    return combined, reasons


def _finalize_symbol(
    ctx: SymbolContext,
    scored: ScoredSymbol,
    scores: dict[str, float],
    regime: Regime,
    config: StrategyConfig,
) -> ScoredSymbol:
    scoring_only = {key: value for key, value in scores.items() if key in config.weights}
    combined = combine_missing_as_zero(scoring_only, config.weights)
    scored.scores = dict(scores)
    if combined is None:
        scored.combined_score = None
        scored.label = Label.AVOID.value
        return scored

    atr_pct = scored.features.get("atr_pct")
    combined, reasons = _apply_vetoes(combined, atr_pct, regime, config)
    scored.combined_score = round(combined, 2)
    scored.regime = regime.value
    scored.veto_reasons = reasons
    label = score_to_label(
        combined,
        strong_buy=settings.label_strong_buy,
        buy=settings.label_buy,
        hold=settings.label_hold,
    )
    scored.label = label.value
    scored.suggested_position_pct = _suggest_size(label.value, atr_pct, regime)
    scored.health = _health(ctx)
    return scored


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
        scored, scores, momentum_pair = _compute_symbol(ctx, regime, all_algo_ids)
        raw_scores[ctx.symbol] = scores
        if momentum_pair is not None:
            momentum_raw.append(momentum_pair)
        results[ctx.symbol] = scored

    # --- Phase 2: cross-sectional rank (replace absolute score with percentile) ---
    _rank_cross_sectional(results, raw_scores, momentum_raw)

    # --- Phase 3: combine + veto + label + sizing + health ---
    for ctx in contexts:
        results[ctx.symbol] = _finalize_symbol(
            ctx,
            results[ctx.symbol],
            raw_scores[ctx.symbol],
            regime,
            config,
        )

    # deterministic ordering by (-combined, symbol)
    ordered = sorted(
        results.values(),
        key=lambda s: (-(s.combined_score if s.combined_score is not None else -1), s.symbol),
    )
    return ordered
