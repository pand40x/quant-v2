# Operasyon — Cron & Deploy

## Günlük çalışma (Dokploy cron, UTC)
BIST seansı UTC 07:00-15:00 (IST 10:00-18:00).

| İş | Komut | Önerilen cron (UTC) |
|---|---|---|
| Akşam fiyat çek | `python -m app.cli ingest-prices --period 1y` | `0 16 * * 1-5` |
| **Günlük yabancı-oranı snapshot** | `python -m app.cli ingest-isyatirim` (foreign) | `15 16 * * 1-5` |
| Akşam sinyal hesapla | `python -m app.cli compute-signals` | `30 16 * * 1-5` |
| Haftalık tam veri tazele | `python -m app.cli ingest-prices --period 5y` | `0 6 * * 0` |
| **Haftalık sermaye olayları + analist** | `python -m app.cli ingest-isyatirim` (capital) | `0 8 * * 0` |
| **Çeyreklik MaliTablo + banka oranları** | `ingest-isyatirim` (financials) + `ingest-bank-ratios` | `0 9 1 */3 *` |
| Haftalık backtest | `python -m app.cli backtest` | `0 7 * * 0` |

> Yabancı-oranı **günlük** çekilmeli — tarihçesi yok; günlük snapshot biriktikçe
> `foreign_flow` için PIT serisi oluşur (geç başlarsan backtest penceresi gecikir).
> `ingest-isyatirim` üçünü de yapar; sıklık ayrımı için ileride alt-komutlara bölünebilir.

> Container içinde `uv run` yerine doğrudan `python -m app.cli ...` (Dockerfile uv
> ile kurulu venv'i aktive eder ya da entrypoint `uv run` ile sarmalanır).

İlk kurulum (bir kez, elle): `python -m app.cli bootstrap --period 5y`.

## Deploy (Dokploy)
- Panel: **https://dokploy.anilsahin.tr** · compose `YYM1NRJpzWil0af2Ifk9w` ·
  env `g3Td1IlKR0f57SSbHzejY`. Kimlik bilgileri macOS keychain'de
  (`DOKPLOY_*` servis adları).
- Compose: `deploy/docker-compose.prod.yml` (build context = repo kökü).
- GitHub `main` push → autoDeploy. Traefik TLS, `DOMAIN` env'i Dokploy'da set edilir.
- Servisler: `mongo` (volume `mongo_data`), `backend` (uvicorn :8000), `frontend`
  (nginx :80, `/api` → backend proxy).

## Yerel geliştirme
```bash
docker compose -f deploy/docker-compose.dev.yml up -d   # sadece Mongo
cd backend && uv run uvicorn app.api.app:app --port 8011 --reload
cd frontend && npm run dev
```

## Sağlık
`GET /health` → `{"status":"ok"}`. Frontend aynı origin'de `/api/*` çağırır.
