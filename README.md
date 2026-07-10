# BIST Quant Scanner

Borsa İstanbul için kişisel, akademik-faktör tabanlı swing-trade tarayıcısı.
Her gün ~259 hisseyi tarar, 0-100 birleşik skor + 4 kademeli etiket
(`STRONG_BUY/BUY/HOLD/AVOID`) + stop/hedef + sağlık göstergesi üretir ve
standart 3 yıllık backtest ile ölçülür. Sonuç ancak PIT-evren ve yürütme
geçerlilik kapıları açıksa kanıt sayılır. **Modüler monolith.**

## Sonuç ve kanıt
Karşılaştırılabilirlik için yalnızca sabit **3 yıllık** standart backtest kullanılır.
Güncel sonuçlar veritabanındaki son koşudan `/api/backtest/latest` ve Backtest sayfasına
gelir; README'ye zamanla bayatlayan performans sayısı sabitlenmez. Tarihsel araştırma
kararları ve TRY-nominal/enflasyon uyarıları [docs/REPORT.md](docs/REPORT.md) ile faz
raporlarında korunur.

## Hızlı başlangıç
```bash
# 1) Mongo (yoksa)
docker compose -f deploy/docker-compose.dev.yml up -d

# 2) Backend
cd backend && uv sync
uv run python -m app.cli bootstrap --period 5y   # resmî kotasyon yaşam döngüsü + yfinance
uv run python -m app.cli repair-prices            # ingest sonrası zorunlu
uv run python -m app.cli compute-signals
uv run python -m app.cli calibrate                 # TRAIN/VALIDATION/TEST + etkin DSR
uv run python -m app.cli backtest
uv run uvicorn app.api.app:app --port 8011

# 3) Frontend
cd frontend && npm install && npm run dev
```

## Yapı
```
backend/   modüler monolith (FastAPI + Beanie/Mongo + pandas + yfinance + Typer)
frontend/  React + Vite + TS + Tailwind (dark varsayılan + light) + TanStack Query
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
