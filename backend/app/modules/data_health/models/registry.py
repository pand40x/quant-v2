"""Per-source registry — pure, DB-free. Single source of truth for which
collection feeds which factor, its ingest CLI, freshness policy and PIT field.

`feeds` values are kept in lockstep with strategy.builtin.MOMENTUM_BREAKOUT algo
ids (scoring + observability) so "which source feeds which factor" never drifts.
`job` maps a source to the cron CLI command that refreshes it (job_runs lookup).
"""
from __future__ import annotations

from dataclasses import dataclass

# Mirrors fundamentals.ingest.EXCLUDED_SECTORS. Duplicated here as a pure constant
# so checks.py stays DB-free (fundamentals.ingest imports yfinance + init_db).
EXCLUDED_SECTORS: frozenset[str] = frozenset({"Banka", "Sigorta"})


@dataclass(frozen=True, slots=True)
class FreshnessPolicy:
    amber_after_days: int      # > this many days old → at least amber
    red_after_days: int        # > this many days old → red
    static: bool = False       # seed source: freshness check is SKIPPED


@dataclass(frozen=True, slots=True)
class SourceSpec:
    id: str
    name_tr: str
    collections: tuple[str, ...]
    feeds: tuple[str, ...]     # algo ids or ("pipeline",) / ("seed",)
    ingest_cmd: str
    freshness: FreshnessPolicy | None  # None → output/manual, reported without threshold
    role: str                  # "input" | "output" | "seed"
    pit_field: str | None      # "available_at" | "release_date" | "event_date" | "date" | None
    job: str | None            # cron CLI command (job_runs.job) or None for seed
    group_tr: str              # manifest group: "Piyasa" | "Temel" | ...
    desc_tr: str               # one-line human description for the manifest


# Threshold rationale (see PLAN-DATA-HEALTH §1):
#  - daily price/signal: 4/7 days (weekend + holiday tolerance).
#  - quarterly financials: 120/220 days (~90d disclosure delay + slack).
#  - analyst snapshot: 14/45 days. foreign daily snapshot: 4/10 days.
#  - capital events scanned monthly: 45/90 days.
_DAILY = FreshnessPolicy(amber_after_days=4, red_after_days=7)
_QUARTERLY = FreshnessPolicy(amber_after_days=120, red_after_days=220)
_ANALYST = FreshnessPolicy(amber_after_days=14, red_after_days=45)
_FOREIGN = FreshnessPolicy(amber_after_days=4, red_after_days=10)
_EVENTS = FreshnessPolicy(amber_after_days=45, red_after_days=90)
_STATIC = FreshnessPolicy(amber_after_days=0, red_after_days=0, static=True)
_BACKTEST = FreshnessPolicy(amber_after_days=30, red_after_days=90)

_PRICE_FEEDS = (
    "momentum_12_1", "trend_leaders", "fifty_two_week", "sector_rotation_short",
    "momentum_acceleration", "mean_reversion_rsi", "short_momentum_3_1",
    "relative_breakout_vs_index", "vol_filter", "low_risk_momentum",
)

REGISTRY: tuple[SourceSpec, ...] = (
    SourceSpec(
        id="prices", name_tr="Fiyatlar (yfinance)", collections=("prices",),
        feeds=_PRICE_FEEDS,
        ingest_cmd="uv run python -m app.cli ingest-prices",
        freshness=_DAILY, role="input", pit_field=None, job="ingest-prices",
        group_tr="Piyasa",
        desc_tr="günlük OHLCV; 259 hisse + XU100 + USDTRY + SYNTH_<sektör>",
    ),
    SourceSpec(
        id="fundamentals", name_tr="Temel (yfinance)", collections=("fundamentals",),
        feeds=("piotroski_fscore", "quality_value_momentum"),
        ingest_cmd="uv run python -m app.cli ingest-fundamentals",
        freshness=_QUARTERLY, role="input", pit_field="release_date",
        job="ingest-fundamentals", group_tr="Temel",
        desc_tr="yıllık bilanço/gelir/nakit (banka·sigorta hariç)",
    ),
    SourceSpec(
        id="isy_financials", name_tr="İş Yatırım MaliTablo",
        collections=("isyatirim_financials",),
        feeds=("piotroski_fscore", "quality_value_momentum"),
        ingest_cmd="uv run python -m app.cli ingest-isyatirim",
        freshness=_QUARTERLY, role="input", pit_field="available_at",
        job="ingest-isyatirim", group_tr="Temel",
        desc_tr="BIST-native yıllık, ana-ortaklık NI, PIT (available_at)",
    ),
    SourceSpec(
        id="analyst", name_tr="Analist konsensüs", collections=("analyst_data",),
        feeds=("analyst_consensus",),
        ingest_cmd="uv run python -m app.cli ingest-fundamentals",
        freshness=_ANALYST, role="input", pit_field=None,
        job="ingest-fundamentals", group_tr="Analist",
        desc_tr="hedef fiyat + öneri (yfinance veya İş Yatırım)",
    ),
    SourceSpec(
        id="foreign", name_tr="Yabancı oran snapshot",
        collections=("foreign_ratio_history",),
        feeds=("foreign_flow",),
        ingest_cmd="uv run python -m app.cli ingest-isyatirim",
        freshness=_FOREIGN, role="input", pit_field="date",
        job="ingest-isyatirim", group_tr="BIST-özgü",
        desc_tr="günlük yabancı-takas %; chg_1w/1m",
    ),
    SourceSpec(
        id="capital_events", name_tr="Sermaye olayları",
        collections=("capital_events",),
        feeds=("dilution_flag",),
        ingest_cmd="uv run python -m app.cli ingest-isyatirim",
        freshness=_EVENTS, role="input", pit_field="event_date",
        job="ingest-isyatirim", group_tr="BIST-özgü",
        desc_tr="bedelli/bedelsiz/temettü (event_date PIT)",
    ),
    SourceSpec(
        id="bank_ratios", name_tr="Banka rasyoları (TBB/İşY)",
        collections=("bank_quarterly_ratios",),
        feeds=("bank_quality",),
        ingest_cmd="uv run python -m app.cli ingest-bank-ratios",
        freshness=_QUARTERLY, role="input", pit_field="available_at",
        job="ingest-bank-ratios", group_tr="BIST-özgü",
        desc_tr="SYR/NPL/ROE/NIM/maliyet (TBB + İşY UFRS)",
    ),
    SourceSpec(
        id="sectors", name_tr="Sektör haritası (seed)", collections=("sectors",),
        feeds=("pipeline",),
        ingest_cmd="uv run python -m app.cli bootstrap",
        freshness=_STATIC, role="seed", pit_field=None, job=None,
        group_tr="Evren",
        desc_tr="sembol→sektör; BLACKLIST/EXCLUDED mantığı",
    ),
    SourceSpec(
        id="index_membership", name_tr="BIST-100 üyeliği (seed)",
        collections=("index_membership",),
        feeds=("pipeline",),
        ingest_cmd="uv run python -m app.cli bootstrap",
        freshness=_STATIC, role="seed", pit_field=None, job=None,
        group_tr="Evren",
        desc_tr="BIST-100 referans üyeliği; geniş tarama evreninin yaşam döngüsü değildir",
    ),
    SourceSpec(
        id="listing_periods", name_tr="Kotasyon yaşam döngüsü (Borsa İstanbul)",
        collections=("listing_periods",),
        feeds=("pipeline",),
        ingest_cmd="uv run python -m app.cli ingest-listings",
        freshness=_STATIC, role="input", pit_field="listed_at", job=None,
        group_tr="Evren",
        desc_tr="resmî ilk işlem ve kalıcı kot dışı tarihleri; survivorship-safe backtest",
    ),
    SourceSpec(
        id="signals", name_tr="Sinyaller (çıktı)", collections=("signals",),
        feeds=("pipeline",),
        ingest_cmd="uv run python -m app.cli compute-signals",
        freshness=_DAILY, role="output", pit_field=None, job="compute-signals",
        group_tr="Çıktı",
        desc_tr="günlük skor/etiket/veto/sizing",
    ),
    SourceSpec(
        id="backtest_runs", name_tr="Backtest koşusu (çıktı)",
        collections=("backtest_runs",),
        feeds=("pipeline",),
        ingest_cmd="uv run python -m app.cli backtest",
        freshness=_BACKTEST, role="output", pit_field=None, job="backtest",
        group_tr="Çıktı",
        desc_tr="standart 3 yıllık backtest sonucu",
    ),
    SourceSpec(
        id="calibration_runs", name_tr="Kalibrasyon (çıktı)",
        collections=("calibration_runs",),
        feeds=("pipeline",),
        ingest_cmd="uv run python -m app.cli calibrate",
        freshness=None, role="output", pit_field=None, job="calibrate",
        group_tr="Çıktı",
        desc_tr="ağırlık kalibrasyonu / validasyon",
    ),
)


def spec_by_id(source_id: str) -> SourceSpec | None:
    return next((s for s in REGISTRY if s.id == source_id), None)
