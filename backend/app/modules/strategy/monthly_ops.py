"""Operational helpers for the monthly strategy cockpit.

These functions do not change the stock-selection model. They turn the locked
monthly basket into execution, monitoring, and audit signals that are safe to
surface in production.
"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime

import pandas as pd

REFERENCE_CAPITAL = 1_000_000
MIN_AVG_VOLUME_TL = 50_000_000


def _round(value: float | None, digits: int = 4) -> float | None:
    if value is None or not math.isfinite(float(value)):
        return None
    return round(float(value), digits)


def _number(value: object) -> float | None:
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        return float(value)
    return None


def _historical_stop_breach(
    df: pd.DataFrame | None,
    entry_date: str | None,
    stop: float | None,
    window_end: pd.Timestamp | None = None,
) -> tuple[str | None, float | None]:
    """First close AFTER the entry day at-or-below the stop → (date, close).

    The rule sells on the breaching CLOSE and parks the money in cash; a
    monitor that only checks the live price forgets a mid-month breach the
    moment the stock bounces back. This scan is what makes 'stopped' sticky.

    `window_end` bounds the scan to the strategy month: the basket closes at
    the next rebalance, so a breach months later belongs to a DIFFERENT
    holding and must not mark this month's row (Ocak-2025 sepetinde
    "2025-06-16'da stop'landı" satırları bu sınır eksikken doğmuştu).
    """
    if df is None or df.empty or stop is None or not entry_date:
        return None, None
    try:
        cutoff = pd.Timestamp(entry_date)
    except (TypeError, ValueError):
        return None, None
    window = df[df.index > cutoff]
    if window_end is not None:
        window = window[window.index < window_end]
    if window.empty or "adj_close" not in window:
        return None, None
    hit = window[window["adj_close"] <= stop]
    if hit.empty:
        return None, None
    return str(pd.Timestamp(hit.index[0]).date()), float(hit["adj_close"].iloc[0])


def panel_close_before(df: pd.DataFrame | None, end: pd.Timestamp | None) -> float | None:
    """Last adjusted close STRICTLY before `end` (None-safe).

    Used as the execution-period-bounded "current" price: for a closed strategy
    month this is its planned t+1 exit close, for the current period the latest
    ingested close.
    Panel prices are back-adjusted, so this also avoids comparing a stale
    unadjusted snapshot price against an adjusted stop level."""
    if df is None or df.empty or "adj_close" not in df:
        return None
    w = df[df.index < end] if end is not None else df
    if w.empty:
        return None
    v = float(w["adj_close"].iloc[-1])
    return v if v > 0 else None


def build_stop_monitor(
    picks: Sequence[Mapping],
    latest_by_symbol: Mapping[str, Mapping],
    price_panel: Mapping[str, pd.DataFrame] | None = None,
    window_end: pd.Timestamp | None = None,
) -> dict:
    rows = []
    for pick in picks:
        symbol = str(pick.get("symbol") or "")
        latest = latest_by_symbol.get(symbol, {})
        df = price_panel.get(symbol) if price_panel else None
        entry = _number(pick.get("entry_price")) or _number(pick.get("last_price"))
        stop = _number(pick.get("stop_price"))
        # Month-bounded ADJUSTED close first; stale snapshot prices are only a
        # fallback (an unadjusted snapshot vs an adjusted stop mixes scales).
        current = (
            panel_close_before(df, window_end)
            or _number(latest.get("last_price"))
            or _number(pick.get("last_price"))
            or entry
        )

        drawdown = (current / entry - 1.0) if current and entry and entry > 0 else None
        distance = (current / stop - 1.0) if current and stop and stop > 0 else None

        breach_date, breach_close = _historical_stop_breach(
            df,
            pick.get("entry_date"),
            stop,
            window_end=window_end,
        )

        if breach_date is not None:
            # A past close already breached the stop — per the rule the
            # position WAS sold and the money sits in cash, regardless of
            # where the price is today.
            status = "stopped"
            action = f"{breach_date} kapanışında stop çalıştı; satıldı — para T+2 sonrası PPF'te bekler."
        elif current is None or stop is None:
            status = "missing"
            action = "Fiyat verisi yok; manuel kontrol et."
        elif current <= stop:
            status = "breached"
            action = "Kapanış böyle kalırsa sat; parayı T+2'de PPF'e park et."
        elif distance is not None and distance <= 0.03:
            status = "near"
            action = "Stopa çok yakın; kapanışı özellikle kontrol et."
        elif distance is not None and distance <= 0.08:
            status = "watch"
            action = "Stop bölgesine yaklaşıyor; alarm açık kalsın."
        else:
            status = "ok"
            action = "Kural değişmedi; pozisyonu tut."

        rows.append(
            {
                "rank": pick.get("rank"),
                "symbol": symbol,
                "entry_price": _round(entry, 2),
                "current_price": _round(current, 2),
                "stop_price": _round(stop, 2),
                "drawdown_from_entry": _round(drawdown),
                "distance_to_stop": _round(distance) if status != "stopped" else None,
                "status": status,
                "action": action,
                "stopped_out": status == "stopped",
                "stop_exit_date": breach_date,
                "stop_exit_price": _round(breach_close, 2),
            }
        )

    counts = Counter(row["status"] for row in rows)
    rows.sort(key=lambda row: (row["distance_to_stop"] is None, row["distance_to_stop"] or 99, row["rank"] or 99))
    return {
        "stopped_count": counts.get("stopped", 0),
        "breached_count": counts.get("breached", 0),
        "near_count": counts.get("near", 0),
        "watch_count": counts.get("watch", 0),
        "rows": rows,
    }


def build_rebalance_checklist(
    *,
    month: str,
    opening_snapshot_available: bool,
    picks_len: int,
    top_n: int,
    snapshot_date: str | None,
    latest_signal_date: str | None,
    drift_changed_count: int,
    position_sizing: str = "inverse_vol",
) -> list[dict]:
    sizing_title = (
        "Ters volatilite ağırlıklı emirler"
        if position_sizing == "inverse_vol"
        else "Eşit ağırlıklı emirler"
    )
    sizing_detail = (
        "API target_weight oranlarını kullan, lotları aşağı yuvarla, kalan nakdi zorla dağıtma."
        if position_sizing == "inverse_vol"
        else "Sermayeyi hisse sayısına böl, lotları aşağı yuvarla, kalan nakdi zorla dağıtma."
    )
    return [
        {
            "id": "opening_snapshot",
            "title": "Ayın ilk işlem günü snapshotı",
            "status": "done" if opening_snapshot_available else "attention",
            "detail": (
                f"{month} açılış listesi {snapshot_date} tarihinden alındı."
                if opening_snapshot_available
                else f"Açılış snapshotı yok; ekran {snapshot_date or 'en erken'} kaydıyla çalışıyor."
            ),
        },
        {
            "id": "basket_size",
            "title": "12 hisse ve sektör sınırı",
            "status": "done" if picks_len == top_n else "attention",
            "detail": f"Sepette {picks_len}/{top_n} hisse var; sektör başına en fazla 2 kuralı uygulanıyor.",
        },
        {
            "id": "position_weight_orders",
            "title": sizing_title,
            "status": "manual",
            "detail": sizing_detail,
        },
        {
            "id": "stop_orders",
            "title": "Kapanış stop alarmları",
            "status": "manual",
            "detail": "Her hisse için giriş fiyatının %10 altına kapanış bazlı alarm kur.",
        },
        {
            "id": "prod_drift",
            "title": "Ay içi prod kayması",
            "status": "attention" if drift_changed_count else "done",
            "detail": (
                f"Son prod {latest_signal_date or 'güncel'} listesinde {drift_changed_count} değişim var; bu ay işlem tetiklemez."
                if drift_changed_count
                else "Son prod listesi açılış sepetiyle uyumlu; ay içi rotasyon yok."
            ),
        },
    ]


def build_liquidity_report(
    picks: Sequence[Mapping],
    reference_capital: float = REFERENCE_CAPITAL,
    min_avg_volume_tl: float = MIN_AVG_VOLUME_TL,
    price_panel: Mapping[str, pd.DataFrame] | None = None,
) -> dict:
    rows = []
    for pick in picks:
        weight = _number(pick.get("target_weight")) or (1.0 / len(picks) if picks else 0.0)
        target_order_tl = reference_capital * weight
        features = pick.get("features") if isinstance(pick.get("features"), Mapping) else {}
        avg_volume_tl = _number(features.get("avg_volume_tl"))
        if avg_volume_tl is None and price_panel is not None:
            avg_volume_tl = _avg_volume_tl(price_panel.get(str(pick.get("symbol") or "")))
        order_adv_pct = target_order_tl / avg_volume_tl if avg_volume_tl and avg_volume_tl > 0 else None

        if avg_volume_tl is None or avg_volume_tl < min_avg_volume_tl or (order_adv_pct is not None and order_adv_pct >= 0.05):
            risk = "high"
        elif order_adv_pct is not None and order_adv_pct >= 0.02:
            risk = "medium"
        else:
            risk = "low"

        rows.append(
            {
                "rank": pick.get("rank"),
                "symbol": pick.get("symbol"),
                "avg_volume_tl": _round(avg_volume_tl, 0),
                "target_order_tl": _round(target_order_tl, 0),
                "order_adv_pct": _round(order_adv_pct),
                "risk": risk,
                "note": (
                    "Parçalı emir ve fiyat limiti kullan."
                    if risk == "high"
                    else "Normal emir disiplini yeterli."
                ),
            }
        )

    counts = Counter(row["risk"] for row in rows)
    rows.sort(key=lambda row: ({"high": 0, "medium": 1, "low": 2}[row["risk"]], row["rank"] or 99))
    return {
        "reference_capital": int(reference_capital),
        "min_avg_volume_tl": int(min_avg_volume_tl),
        "high_risk_count": counts.get("high", 0),
        "medium_risk_count": counts.get("medium", 0),
        "rows": rows,
    }


def _avg_volume_tl(df: pd.DataFrame | None, days: int = 20) -> float | None:
    if df is None or df.empty or "volume" not in df.columns:
        return None
    price_col = "close" if "close" in df.columns else "adj_close" if "adj_close" in df.columns else None
    if price_col is None:
        return None
    window = df.tail(days)
    if window.empty:
        return None
    traded = window[price_col].astype(float) * window["volume"].astype(float)
    return float(traded.mean())


def _series_return(df: pd.DataFrame | None, days: int) -> float | None:
    if df is None or df.empty or len(df) <= days:
        return None
    close = df["close"] if "close" in df.columns else df["adj_close"]
    start = float(close.iloc[-days - 1])
    end = float(close.iloc[-1])
    return end / start - 1.0 if start > 0 else None


def _realized_vol(df: pd.DataFrame | None, days: int = 20) -> float | None:
    if df is None or df.empty or len(df) <= days:
        return None
    close = df["adj_close"] if "adj_close" in df.columns else df["close"]
    returns = close.pct_change().dropna().tail(days)
    if len(returns) < 5:
        return None
    return float(returns.std(ddof=1) * math.sqrt(252))


def _drawdown(df: pd.DataFrame | None, days: int = 63) -> float | None:
    if df is None or df.empty:
        return None
    close = df["close"] if "close" in df.columns else df["adj_close"]
    window = close.tail(days)
    if window.empty:
        return None
    peak = float(window.max())
    latest = float(window.iloc[-1])
    return latest / peak - 1.0 if peak > 0 else None


def build_macro_risk(regime: str | None, benchmark: pd.DataFrame | None, fx: pd.DataFrame | None) -> dict:
    indicators = [
        {"id": "regime", "label": "Rejim", "value": regime or "UNKNOWN"},
        {"id": "bist_20d_return", "label": "BIST 20g", "value": _round(_series_return(benchmark, 20))},
        {"id": "bist_20d_vol", "label": "BIST vol", "value": _round(_realized_vol(benchmark, 20))},
        {"id": "bist_63d_drawdown", "label": "BIST DD", "value": _round(_drawdown(benchmark, 63))},
        {"id": "usdtry_20d_return", "label": "USDTRY 20g", "value": _round(_series_return(fx, 20))},
    ]

    score = 0
    if regime == "PANIC":
        score += 45
    elif regime == "BEAR":
        score += 25
    elif regime in (None, "UNKNOWN"):
        score += 10

    vol = next(i["value"] for i in indicators if i["id"] == "bist_20d_vol")
    dd = next(i["value"] for i in indicators if i["id"] == "bist_63d_drawdown")
    fx_ret = next(i["value"] for i in indicators if i["id"] == "usdtry_20d_return")

    if vol is not None and vol >= 0.50:
        score += 25
    elif vol is not None and vol >= 0.35:
        score += 12
    if dd is not None and dd <= -0.10:
        score += 20
    elif dd is not None and dd <= -0.05:
        score += 10
    if fx_ret is not None and abs(fx_ret) >= 0.08:
        score += 15
    elif fx_ret is not None and abs(fx_ret) >= 0.04:
        score += 8

    if score >= 55:
        level = "high"
        exposure_band = [0.85, 1.00]
    elif score >= 30:
        level = "elevated"
        exposure_band = [0.90, 1.05]
    else:
        level = "normal"
        exposure_band = [1.00, 1.10]

    return {
        "level": level,
        "score": min(score, 100),
        "auto_trade": False,
        "exposure_band": exposure_band,
        "recommended_action": "Sepeti otomatik değiştirme; sadece emir boyutu ve risk farkındalığı için kullan.",
        "indicators": indicators,
    }


def build_monthly_journal(month: str, rebalances: Sequence[Mapping]) -> dict:
    row = next((rb for rb in rebalances if str(rb.get("date", ""))[:7] == month), None)
    if row is None:
        return {
            "month": month,
            "status": "open",
            "note": "Bu ay için kapanmış backtest dönemi henüz yok; ay sonunda günlük otomatik dolacak.",
        }

    ret = float(row.get("ret", 0.0) or 0.0)
    benchmark_ret = float(row.get("benchmark_ret", 0.0) or 0.0)
    excess = ret - benchmark_ret
    return {
        "month": month,
        "status": "closed",
        "date": pd.Timestamp(row.get("date")).strftime("%Y-%m-%d"),
        "strategy_ret": _round(ret),
        "benchmark_ret": _round(benchmark_ret),
        "excess_ret": _round(excess),
        "beat_benchmark": excess > 0,
        "picks": list(row.get("picks") or []),
        "note": "Backtest dönem günlüğü; gerçekleşen kişisel işlem fiyatları farklı olabilir.",
    }


def operation_summary(stop_monitor: Mapping, liquidity: Mapping, macro_risk: Mapping) -> dict:
    risk_items = []
    if stop_monitor.get("stopped_count"):
        risk_items.append(f"{stop_monitor['stopped_count']} pozisyon stop'landı (nakitte)")
    if stop_monitor.get("breached_count"):
        risk_items.append(f"{stop_monitor['breached_count']} stop ihlali")
    if stop_monitor.get("near_count"):
        risk_items.append(f"{stop_monitor['near_count']} stopa yakın")
    if liquidity.get("high_risk_count"):
        risk_items.append(f"{liquidity['high_risk_count']} likidite dikkat")
    if macro_risk.get("level") in {"elevated", "high"}:
        risk_items.append(f"makro risk {macro_risk['level']}")

    return {
        "status": "attention" if risk_items else "ok",
        "risk_items": risk_items,
        "next_action": risk_items[0] if risk_items else "Kural değişmedi; sepeti ve stop alarmlarını izle.",
        "generated_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
    }
