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

## Cron wrapper + canlı izleme (`modules/ops`)

Yukarıdaki tablo "ham komut" görünümüdür. **Üretimde her iş tek bir sarmalayıcıdan**
geçer: `python -m app.cli cron run <job>`. Sarmalayıcı (`modules/ops/runner.py`) her
koşuyu **stamp + lock + retry + timeout + holiday-guard** ile sarar ve `job_runs`
koleksiyonuna kalıcı kayıt yazar — Data Health panelinin tek doğru kaynağı.

İş adları (CLI): `prices` (ingest-prices → repair-prices), `foreign-snapshot`,
`signals`, `fundamentals`, `isy-capital`, `isy-financials`, `bank-ratios`,
`backtest`, `calibrate`. Tam tasarım: **docs/PLAN-CRON-MONITORING.md** (§1 job
katalogu, §6.5 prod crontab).

```bash
uv run python -m app.cli cron run backtest        # tek iş, stamp'li koş
uv run python -m app.cli cron run signals --date 2026-06-02 --force
uv run python -m app.cli cron list                # tüm işler + son durum/renk
uv run python -m app.cli cron status prices -n 10 # bir işin son N koşusu
```

Davranış (PLAN §2/§3/§5):
- **Bağımlılık:** `signals` o günün `prices` koşusu **ok** değilse atlar
  (`status=skipped`, exit 0). `backtest` hiç fiyat verisi yoksa atlar (`prices(any)`).
- **Locking:** `fcntl.flock` (`${QUANT_RUN_DIR}/locks/<job>.lock`); kilit alınamazsa
  "already running" → kayıt yazılmaz, exit 0 (cron retry tetiklenmez).
- **Retry/backoff + timeout:** ağ işlerinde 1-2 deneme, exponential backoff (cap 300s);
  her iş `timeout_s` ile sarılı (default 30dk, backtest/calibrate 60dk).
- **Holiday/weekend guard:** günlük işler (prices/foreign/signals) tatil/hafta sonu
  no-op (`core/clock.is_trading_day` + `data/seed/bist_holidays.txt`); `--force` atlar.
- **Status sözlüğü:** `ok | fail | skipped | running`. Data Health: ok+taze→yeşil,
  skipped→amber, fail→kırmızı, bayat running (zombie)→kırmızı, kayıt yok→unknown.
- **Alert (opsiyonel):** `QUANT_ALERT_TELEGRAM=1` + `QUANT_TELEGRAM_BOT_TOKEN/_CHAT_ID`
  set ise yalnız fail / ardışık-2.-skip'te kısa mesaj (best-effort, job'u düşürmez).

Çevre değişkenleri: `QUANT_RUN_DIR` (kilit+log kökü; yerel default
`~/Library/Application Support/quant-v2/`, container `/data/run`).

### Zamanlayıcı artefaktları
- **Yerel (macOS launchd):** örnek `deploy/launchd/tr.anilsahin.quant.prices.plist`
  (TZ=Europe/Istanbul, hafta içi 18:30). Yükle:
  `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/tr.anilsahin.quant.prices.plist`.
  Her iş için bir plist (klonla, Label + son cron-arg + `StartCalendarInterval` değiştir).
- **Prod (Dokploy):** `deploy/crontab` (UTC, 9 satır). **Tercih: Dokploy "Schedules"** —
  her satır bir zamanlanmış görev (`uv run python -m app.cli cron run <job> --host dokploy`,
  Service `quant_v2_backend`); ek servis/crond gerekmez. Alternatif (option A) container-içi
  crond: `deploy/docker-compose.prod.yml` içindeki yorumlu `cron` servisini aç
  (Dockerfile'a `cron` kur + `COPY deploy/crontab /etc/cron.d/quant`).

## Deploy (Dokploy)
- Panel: **https://dokploy.anilsahin.tr** · compose `8uTrsWrdBJMDaM43NtUlD` ·
  env `g3Td1IlKR0f57SSbHzejY`. Kimlik bilgileri macOS keychain'de
  (`DOKPLOY_*` servis adları).
- Compose: `docker-compose.prod.yml` (build context = repo kökü).
- GitHub `main` push → autoDeploy. Traefik TLS, `DOMAIN` env'i Dokploy'da set edilir.
- Servisler: `quant_v2_mongo` (volume `quant_v2_mongo_data`), `quant_v2_backend`
  (uvicorn :8000), `frontend` (nginx :8080, `/api` → backend proxy).

## Yerel geliştirme
```bash
docker compose -f deploy/docker-compose.dev.yml up -d   # sadece Mongo
cd backend && uv run uvicorn app.api.app:app --port 8011 --reload
cd frontend && npm run dev
```

## Sağlık
`GET /health` → `{"status":"ok"}`. Frontend aynı origin'de `/api/*` çağırır.
