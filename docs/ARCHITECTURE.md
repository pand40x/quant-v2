# Mimari — Modüler Monolith

Tek deploy edilebilir backend süreci, içeride sıkı sınırlı ve bağımsız test
edilebilir modüller. Çekirdek prensip: **domain tipleri ve algoritmalar saftır
(I/O yok)** → MongoDB olmadan, sentetik fiyat çerçeveleriyle unit-test edilir.

## Katmanlar

```
backend/app/
├── core/            config (tek ayar kaynağı), db (Beanie init), clock (look-ahead)
├── domain/          SAF tipler: Label/Regime enum, AlgorithmResult, ScoredSymbol, labels
└── modules/
    ├── market_data/  yfinance kaynağı · repository (Beanie izole) · sentetik sektör endeksleri
    ├── universe/     seed yükleme · resolve_universe (point-in-time + likidite) · repository
    ├── algorithms/   base.Algorithm · indicators · scoring + gözlem faktörleri · regime · registry
    ├── strategy/     config · combiners (missing_as_zero) · builtin (momentum_breakout)
    ├── pipeline/     data_loader · runner (combine/veto/label/sizing/health) · engine · selection
    ├── backtest/     engine (standart 3yr) · kalibrasyon · horizon · metrics · repository
    ├── data_health/  saf kontroller · probe repository · manifest/servis
    ├── ops/          cron wrapper · job kayıtları · kilit/retry/uyarı
    └── signals/      compute_all_signals · repository · models
└── api/             FastAPI app + routes
└── cli.py           Typer: bootstrap · ingest-listings · ingest-prices · compute-signals · calibrate · backtest
```

## Modülerliği gerçekten sağlayan kurallar

1. **Repository sınırı** — Beanie/Mongo yalnızca her modülün `repository`'sinde.
   Pipeline ve algoritmalar ODM'e dokunmaz → DB'siz unit-test.
2. **Saf domain** — `domain/` hiçbir şey import etmez (ne Beanie ne ağ).
   Algoritmalar `compute(ctx) -> AlgorithmResult`; stateless, ağ/DB/state yok.
3. **Tek `at`/Clock zinciri** — "o gün ne biliyorduk?" sorusu tek kapıdan geçer;
   look-ahead + determinizm garanti.
4. **Aynı kod live + backtest** — `resolve_universe`, `build_contexts`,
   `run_strategy` ikisinde de birebir aynı; sadece `at` farklı.

## Veri akışı

```
yfinance ──► market_data.ingest ──► MongoDB(prices, SYNTH_*)
seed CSV ──► universe.seed ───────► MongoDB(sectors, membership, bank_ratios)

compute / backtest:
  load_full_panel() ─► resolve_universe(at) ─► build_contexts(at)
       ─► run_strategy → scores → cross-sectional momentum rank
       ─► combine(missing_as_zero) → veto → label → sizing → health
  live:     write_signals(signals)            ─► API ─► Frontend
  backtest: monthly rebalance → equity curve  ─► backtest_runs ─► API ─► Frontend
```

## Teknoloji
Backend: Python 3.12, FastAPI, **Beanie 2.x (pymongo async)** + MongoDB, pandas/
numpy, yfinance, Typer. Frontend: React + Vite + TS + Tailwind (dark varsayılan + light) + TanStack
Query. Deploy: Docker Compose + Dokploy + Traefik.

> Not: Beanie 2.x motor'ü bıraktı; `pymongo.AsyncMongoClient` +
> `Document.get_pymongo_collection()` kullanılır.
