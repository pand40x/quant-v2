# BIST Quant Scanner

Borsa İstanbul için kişisel, akademik-faktör tabanlı swing-trade tarayıcısı.
Her gün ~259 hisseyi tarar, 0-100 birleşik skor + 4 kademeli etiket
(`STRONG_BUY/BUY/HOLD/AVOID`) + stop/hedef + sağlık göstergesi üretir ve
standart 3 yıllık backtest ile kendini doğrular. **Modüler monolith.**

## Sonuç (son backtest, 2.94 yıl)
Strateji **CAGR %84.0 / Sharpe 1.76**, BIST100 **%47.5 / 1.55** — **+%33.9 yıllık
alpha**. Ayrıntı: [docs/REPORT.md](docs/REPORT.md). *(TRY nominal — enflasyon notu
raporda.)*

## Hızlı başlangıç
```bash
# 1) Mongo (yoksa)
docker compose -f deploy/docker-compose.dev.yml up -d

# 2) Backend
cd backend && uv sync
uv run python -m app.cli bootstrap --period 5y   # veri (yfinance → Mongo)
uv run python -m app.cli compute-signals
uv run python -m app.cli backtest
uv run uvicorn app.api.app:app --port 8011

# 3) Frontend
cd frontend && npm install && npm run dev
```

## Yapı
```
backend/   modüler monolith (FastAPI + Beanie/Mongo + pandas + yfinance + Typer)
frontend/  React + Vite + TS + Tailwind (light, full-width) + TanStack Query
deploy/    docker-compose (dev/prod) + Dokploy/Traefik
docs/      ARCHITECTURE · ALGORITHMS · BACKTEST · REPORT
data/seed/ sektör/üyelik/banka seed CSV'leri
```

## Dokümanlar
- [Mimari](docs/ARCHITECTURE.md) · [Algoritmalar](docs/ALGORITHMS.md) ·
  [Backtest metodolojisi](docs/BACKTEST.md) · [Backtest raporu](docs/REPORT.md)
- Geliştirici rehberi & invariant'lar: [CLAUDE.md](CLAUDE.md)

## Deploy
GitHub `main` push → Dokploy autoDeploy (`dokploy.anilsahin.tr`), Traefik TLS,
Mongo Dokploy-managed. Bkz. `deploy/docker-compose.prod.yml`.
