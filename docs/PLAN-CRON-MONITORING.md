# PLAN — CRON + CANLI İZLEME (quant-v2)

**Durum: TASARIM. Bu doküman henüz UYGULANMADI.** Amaç: veri + algoritma + backtest
motorlarının kendiliğinden sağlıklı kalması için sürdürülebilir bir zamanlama (cron)
ve canlı izleme (job_runs + Data Health paneli) stratejisi.

İlkeler (CLAUDE.md invariant'larına saygı):
- Beanie/Mongo'ya **yalnız** `*/repository.py` dokunur → `job_runs` için yeni
  `modules/ops/` (models + repository) açılır; wrapper repository'yi çağırır.
- Backtest **standart 3 yıl** sabit (`config.backtest_years`) — cadence değişir,
  timerange asla.
- Look-ahead disiplini: foreign snapshot **günlük** birikmeli (tarihçe yok), geç
  başlama PIT serisini geciktirir → en kritik günlük iş.
- Determinizm/idempotency: her iş aynı `--date` ile tekrar koşulduğunda upsert eder,
  çift kayıt üretmez.

İki hedef ortam (her ikisi de tasarlanır, deploy **henüz yapılmadı**, git remote yok):
- **Yerel (macOS):** `launchd` LaunchAgent'lar, TZ = Europe/Istanbul (yerel saat).
- **Prod (Dokploy, ileride):** container içi `cron` / Dokploy Scheduled Job,
  container TZ = UTC (mevcut `docs/OPERATIONS.md` UTC tablosuyla uyumlu).

> Mevcut `docs/OPERATIONS.md` UTC cron tablosunu **değiştirmiyoruz**; bu doküman onu
> kapsayıp wrapper + izleme + locking + holiday katmanını ekler. İki tablo bilerek
> verildi: OPERATIONS.md = "ham komut + UTC" (Dokploy), bu dosya = "tam strateji".

---

## 1. JOB CATALOG (zamanlama tablosu)

BIST seansı: hafta içi, kapanış ~18:00 IST; veriler ~18:15-18:30'da oturur. Bu yüzden
fiyat ve sinyal işleri 18:30 IST'den sonra. Cron ifadeleri **iki kolonda**: yerel
launchd (Europe/Istanbul saatiyle düşünülür) ve prod UTC (yaz saati IST = UTC+3).

| # | Job (cron job adı)   | CLI komutu                          | Cadence            | Yerel saat (IST) | Prod cron (UTC)    | Neden                                                                 |
|---|----------------------|-------------------------------------|--------------------|------------------|--------------------|----------------------------------------------------------------------|
| 1 | `prices`             | `ingest-prices --period 1y`         | Hafta içi, kapanış sonrası | 18:30 Pzt-Cum | `30 15 * * 1-5`   | Günlük OHLCV; her şeyin kökü. Kapanış+oturma payı için 18:30.        |
| 2 | `foreign-snapshot`   | `ingest-isyatirim` (foreign kısmı)  | Hafta içi, günlük  | 18:40 Pzt-Cum    | `40 15 * * 1-5`   | Yabancı-oran **tarihçesi yok** → her gün snapshot = ileri-biriken PIT serisi. Kaçırılan gün = kalıcı boşluk. |
| 3 | `signals`            | `compute-signals`                   | Hafta içi, fiyat sonrası | 18:55 Pzt-Cum | `55 15 * * 1-5`   | Canlı sinyaller; #1'e (zorunlu) + #2'ye (best-effort) bağlı.         |
| 4 | `fundamentals`       | `ingest-fundamentals`               | Haftalık           | Cmt 07:00        | `0 4 * * 6`       | yfinance temel veri + analist; yavaş değişir, hafta sonu off-peak.    |
| 5 | `isy-capital`        | `ingest-isyatirim` (capital events) | Haftalık           | Paz 08:00        | `0 5 * * 0`       | Sermaye olayları (bedelli/bedelsiz) → `dilution_flag`; haftalık yeter.|
| 6 | `isy-financials`     | `ingest-isyatirim` (MaliTablo)      | Çeyreklik          | Ayın 1'i 09:00 (Oca/Nis/Tem/Eki) | `0 6 1 1,4,7,10 *` | Bilanço çeyreklik yayınlanır; PIT `available_at` ile girer.        |
| 7 | `bank-ratios`        | `ingest-bank-ratios`                | Çeyreklik          | Ayın 1'i 09:30 (Oca/Nis/Tem/Eki) | `0 6 1 1,4,7,10 *` | TBB banka oranları (SYR/NPL/ROE/NIM); çeyreklik. Dosya yoksa no-op.   |
| 8 | `backtest`           | `backtest`                          | Haftalık           | Paz 07:00        | `0 4 * * 0`       | Standart 3yr backtest; rejim sağlık kontrolü. Sık koşmak gereksiz.   |
| 9 | `backfill-foreign`   | `backfill-foreign`                  | Manuel / tek sefer | —                | —                  | İnce seed (chg_1w/1m). Tekrar koşmak idempotent ama gereksiz; manuel.|
|10 | `calibrate`          | `calibrate`                         | Aylık / manuel     | Ayın 1'i 10:00   | `0 7 1 * *`       | Ağırlık doğrulama; nadir. Karar **OOS marjı** ister, otomatik benimsemez. Çıktı = rapor. |
|11 | `calibrate-extended` | `calibrate-extended`                | Manuel             | —                | —                  | Faz-3 deneyi (11-faktör). Sadece elle koşulur, üretimi etkilemez.    |

Notlar:
- **#6 ve #7 aynı gün/saat çakışmasın** — locking iş-bazlıdır (her job kendi
  kilidi), ama Mongo/İşY yükünü dağıtmak için prod'da 06:00 vs 06:05 verilebilir.
- **#1→#2→#3 zinciri aynı akşam**; aralarında 10-15 dk pay (her biri ~birkaç dk).
- **Hafta sonu işleri** (4,5,8) `1y` fiyatı tazelemez; gerekiyorsa Paz sabahı #1'in
  `--period 5y` varyantı eklenebilir (OPERATIONS.md'deki "haftalık tam veri tazele"),
  bu planda opsiyonel — küçük tutmak için varsayılan dışı.
- `bootstrap` cron'a **girmez**: tek seferlik elle kurulum (`bootstrap --period 5y`).

---

## 2. BAĞIMLILIK SIRASI (dependency ordering)

```
prices (#1, ZORUNLU)
   ├─→ foreign-snapshot (#2, best-effort, bağımsız ama aynı akşam)
   └─→ signals (#3)         signals; prices ZORUNLU upstream, foreign best-effort
backtest (#8)  ← prices + signals geçmişine dayanır (haftalık, ayrı tetiklenir)
fundamentals/isy-* (#4-7) → signals'ın gözlem faktörlerini besler (yumuşak bağ)
```

Kural seti:
1. **Sert bağ (hard):** `signals` çalışmadan önce **bugünkü `prices` başarılı**
   olmalı. Wrapper, job tanımındaki `requires=["prices"]` listesine bakar; bugün
   (`as_of` günü) için son `prices` koşusu `ok` değilse **signals'ı SKIP eder**,
   `status="skipped"`, `error="upstream prices not ok"` stamp'ler ve alert atar.
   Downstream'i koşturmamak veri bütünlüğünü korur (eski fiyatla sinyal üretmeyiz).
2. **Yumuşak bağ (soft):** `foreign-snapshot`, `fundamentals`, `isy-*` başarısız olsa
   bile `signals` koşar (faktörler `missing_as_zero` ile zaten eksiğe dayanıklı);
   yalnız **amber** uyarı + log. Bu invariant #2'yi (eksik faktör atılmaz) korur.
3. **Backtest bağı:** `backtest` ayrı (haftalık) tetiklenir; o anki DB durumuyla
   koşar. Upstream "bugünkü prices" şartı yok (3yr geçmiş zaten yüklü); ama hiç
   `prices` yoksa boş DB'de anlamsız → wrapper `requires=["prices(any)"]` ile en az
   bir başarılı `prices` varlığını kontrol eder, yoksa skip.
4. **Upstream failure = downstream skip + alert.** Skip de bir `job_runs` kaydıdır
   (`status="skipped"`), Data Health'te **amber** (kırmızı değil — kasıtlı atlama).

`requires` semantiği (wrapper'da):
- `"prices"` → bugünün (`as_of_date`) `prices` koşusu `status="ok"` olmalı.
- `"prices(any)"` → herhangi bir tarihte en az bir `ok` koşu olmalı.

---

## 3. GÜVENİLİRLİK (reliability)

**Idempotency.** Her iş bir `as_of` tarihiyle çalışır ve upsert eder
(`compute-signals --date`, fiyat upsert by `(symbol,date)`, snapshot upsert by
`(symbol,date)`). Aynı job aynı gün iki kez koşarsa **çift kayıt yok**. `backtest`
ve `calibrate` her koşuda yeni run yazar (created_at ile sıralı) — bu kasıtlı
(geçmiş run'lar korunur); izleme "son run"a bakar.

**Locking (örtüşen koşu yok).** Dosya-bazlı kilit, `fcntl.flock` (LOCK_EX|LOCK_NB):
- Kilit yolu: `${QUANT_RUN_DIR}/locks/<job>.lock` (yerel default
  `~/Library/Application Support/quant-v2/locks/`, container `/data/run/locks/`).
- Kilit alınamazsa → "already running" → `job_runs` kaydı yazılmaz (gürültü olmasın),
  STDERR'e tek satır log + exit code 0 (cron retry'ı tetiklemesin). Aynı job'ın
  uzun koşusu varken cron tekrar tetiklerse sessizce atlanır.
- launchd'de ayrıca `ThrottleInterval` ve içerikçe kilit; çift güvence.

**Retry + backoff.** Ağ işleri (yfinance, İşY) kırılgan. Wrapper job tanımındaki
`retries` (default 0; ağ işlerinde 2) + `backoff_base_s` (default 30) ile
**exponential backoff** uygular: deneme `i` başarısızsa `backoff_base * 2**i` sn
bekler (cap 300 sn). Tüm denemeler tükenince `status="fail"`. Retry'lar **tek**
`job_runs` kaydında toplanır (`attempts` alanı artar), spam yapmaz.

**Timeout.** Her job tanımında `timeout_s` (default 1800 = 30 dk; backtest/calibrate
3600). Wrapper `asyncio.wait_for` ile sarar; aşılırsa job iptal, `status="fail"`,
`error="timeout after Ns"`. Asılı bir iş gece boyu kilidi tutamaz.

**Hata yakalama.** Wrapper job fonksiyonunu try/except içinde koşar; exception →
`status="fail"`, `error` = tip + mesaj (ilk ~500 karakter) + traceback log dosyasına.
Process exit code: ok=0, fail=1, skipped=0 (skip cron'u kırmaz).

**Alerting.**
- **Log tabanlı (her zaman):** `${QUANT_RUN_DIR}/logs/<job>.log` (aşağı bkz.) ve
  fail satırı STDERR'e. launchd ayrıca `StandardErrorPath`'e yazar.
- **Telegram (opsiyonel):** kullanıcının ortamında `telegram` skill'i var. Wrapper,
  `QUANT_ALERT_TELEGRAM=1` ve `QUANT_TELEGRAM_*` env set ise **yalnız `fail` ve
  ardışık-2.-`skipped`** durumunda kısa mesaj atar (ok'larda sessiz):
  `⚠️ quant-v2 [<job>] FAIL @ <ts> — <error first line> (dur <Ns>)`.
  İmplementasyon, repository'den bağımsız küçük bir `ops/notify.py` (best-effort,
  alert hatası job'u düşürmez). Telegram entegrasyonu **opsiyonel** ve gevşek bağlı.
- Eşik: aynı job 1 başarısızlıkta bildir; **kar yağmuru önleme** için aynı job için
  ardışık fail'lerde her seferinde değil — 1., 3., sonra her 6 saatte bir (wrapper
  son alert zamanını `job_runs`'tan türetir).

---

## 4. OBSERVABILITY — `job_runs` (monitör canlı olmalı)

Her job çalışması (skip dahil) kalıcı bir `job_runs` belgesi yazar. Bu, Data Health
panelinin tek doğru kaynağıdır.

### 4.1 Koleksiyon şeması — `modules/ops/models.py`

```python
# backend/app/modules/ops/models.py
from __future__ import annotations
from datetime import datetime
import pymongo
from beanie import Document
from pydantic import Field

class JobRun(Document):
    """Her cron job çalışmasının kalıcı kaydı. Data Health'in kaynağı."""
    job: str                                  # "prices", "signals", ...
    started_at: datetime                      # UTC, wrapper start'ta stamp
    finished_at: datetime | None = None       # UTC, finish/fail/skip'te
    status: str = "running"                    # running|ok|fail|skipped
    rows: int | None = None                   # işlenen kayıt (job döndürür)
    error: str | None = None                  # fail/skip nedeni (≤500 char)
    duration_s: float | None = None           # finished-started
    attempts: int = 1                         # retry sayacı
    as_of_date: str | None = None             # "YYYY-MM-DD" iş günü (idempotency/upstream)
    host: str | None = None                   # "local" | "dokploy"
    trigger: str = "cron"                     # cron|manual

    class Settings:
        name = "job_runs"
        indexes = [
            pymongo.IndexModel([("job", 1), ("started_at", -1)]),   # son-run sorgusu
            pymongo.IndexModel([("job", 1), ("status", 1), ("started_at", -1)]),  # son-success
            pymongo.IndexModel([("started_at", -1)]),               # global akış + TTL süpürme
        ]
```

`DOCUMENT_MODELS`'e `JobRun` eklenir (`core/db.py`). **Beanie'ye yalnız repository
dokunur** kuralı için tüm okuma/yazma `modules/ops/repository.py`'de.

### 4.2 Wrapper start/finish/error stamp akışı (repository fonksiyonları)

```python
# backend/app/modules/ops/repository.py
async def start_run(job, as_of_date, host, trigger, attempts=1) -> str:
    run = JobRun(job=job, started_at=utcnow(), status="running",
                 as_of_date=as_of_date, host=host, trigger=trigger, attempts=attempts)
    await run.insert();  return str(run.id)

async def finish_run(run_id, status, rows=None, error=None):
    run = await JobRun.get(run_id)
    run.finished_at = utcnow()
    run.status = status
    run.rows = rows
    run.error = (error or "")[:500] or None
    run.duration_s = (run.finished_at - run.started_at).total_seconds()
    await run.save()

async def bump_attempt(run_id):           # retry'da
    run = await JobRun.get(run_id); run.attempts += 1; await run.save()
```

Akış: `start_run` (status=running) → job koş → başarı `finish_run("ok", rows)` /
hata `finish_run("fail", error=...)` / atla `finish_run("skipped", error=reason)`.
**running** kaydı, çöken process'i (asla finish stamp'lemeyen) tespit için kullanılır:
panel, `started_at` üstünden `timeout_s + 5dk` geçmiş `running` kaydını **"stale →
kırmızı"** sayar (zombie run).

### 4.3 Data Health panelinin sorguları (sibling `modules/data_health/`)

Panel `job_runs`'ı job bazında özetler. Repository (ops) şu yardımcıları sağlar,
`data_health` bunları çağırır (modüller arası repository çağrısı serbest):

```python
async def last_run(job)     -> JobRun | None:   # son herhangi koşu
    return await JobRun.find({"job": job}).sort("-started_at").first_or_none()

async def last_success(job) -> JobRun | None:   # son ok
    return await JobRun.find({"job": job, "status": "ok"}).sort("-started_at").first_or_none()

async def consecutive_failures(job, limit=20) -> int:
    # son N koşuyu (running hariç) tara, baştan ok görene dek fail/skip say
    runs = await JobRun.find({"job": job, "status": {"$ne": "running"}}) \
                       .sort("-started_at").limit(limit).to_list()
    n = 0
    for r in runs:
        if r.status == "ok": break
        n += 1
    return n
```

**Renk kuralı (data_health, per job):**
- **GREEN:** son koşu `ok` **ve** `started_at` beklenen cadence içinde taze
  (örn. günlük iş < 36 s, haftalık iş < 8 gün — eşik `data_health` tarafında
  `freshness_max_age` ile tanımlanır).
- **AMBER:** son koşu `skipped` (kasıtlı upstream atlama) **veya** `ok` ama bayat
  (cadence aşıldı) **veya** `consecutive_failures == 1`.
- **RED:** `consecutive_failures >= 2` **veya** son koşu `fail` **veya** stale
  `running` (zombie) **veya** o job için hiç kayıt yok (hiç koşmadı).

Panelin döndüreceği özet (her job için):
```json
{ "job": "prices", "color": "green",
  "last_run": "2026-06-02T15:30:11Z", "last_success": "2026-06-02T15:30:11Z",
  "status": "ok", "rows": 259, "duration_s": 42.1, "consecutive_failures": 0 }
```
> Bu, `data_health` modülünün (sibling task) yeşil/amber/kırmızı + son-run/başarı
> gereksinimini birebir karşılar. `data_health` **mantığı** (eşikler, kompozit) o
> task'ta; `job_runs` **verisi + sorguları** burada. Sınır net: ops = kayıt,
> data_health = yorum/sunum.

---

## 5. TEK GİRİŞ NOKTASI — `cron run <job>`

`cli.py`'ye tek bir alt-uygulama eklenir: `python -m app.cli cron run <job>`. Bu
wrapper **her** job'u job_runs stamp'leme + locking + retry + timeout + logging ile
sarar. Tek tip giriş = tek tip izleme.

### 5.1 Job kayıt defteri (registry)

```python
# backend/app/modules/ops/jobs.py
from dataclasses import dataclass, field
from collections.abc import Awaitable, Callable

@dataclass(frozen=True)
class JobSpec:
    name: str
    run: Callable[[str | None], Awaitable[int]]  # async fn(as_of_date) -> rows işlenen
    requires: tuple[str, ...] = ()               # ("prices",) / ("prices(any)",)
    retries: int = 0
    backoff_base_s: int = 30
    timeout_s: int = 1800

# Her job, mevcut modül fonksiyonunu çağıran ince bir async sarmalayıcı (lazy import).
JOBS: dict[str, JobSpec] = {
  "prices":           JobSpec("prices",           _prices,        retries=2, timeout_s=1800),
  "foreign-snapshot": JobSpec("foreign-snapshot", _isy_foreign,   retries=2),
  "signals":          JobSpec("signals",          _signals,       requires=("prices",)),
  "fundamentals":     JobSpec("fundamentals",     _fundamentals,  retries=1),
  "isy-capital":      JobSpec("isy-capital",      _isy_capital,   retries=1),
  "isy-financials":   JobSpec("isy-financials",   _isy_financials,retries=1, timeout_s=3600),
  "bank-ratios":      JobSpec("bank-ratios",      _bank_ratios),
  "backtest":         JobSpec("backtest",         _backtest, requires=("prices(any)",), timeout_s=3600),
  "calibrate":        JobSpec("calibrate",        _calibrate,     timeout_s=3600),
}
```

> İş fonksiyonları **mevcut** ingest/compute fonksiyonlarını çağırır; iş mantığı
> kopyalanmaz (surgical). `ingest-isyatirim` bugün üçünü birlikte yapıyor; ileride
> alt-fonksiyonlara bölünürse `foreign-snapshot`/`isy-capital`/`isy-financials`
> ayrı çağırır (OPERATIONS.md notuyla aynı yön). Bölünene dek üçü de aynı
> `bootstrap_isyatirim`'i çağırabilir (cadence farkı cron'da, içerik idempotent).

### 5.2 Wrapper imzası + davranışı

```python
# backend/app/modules/ops/runner.py
async def run_job(
    job: str,
    *,
    as_of_date: str | None = None,   # None → core.clock ile bugünün iş günü
    host: str = "local",
    trigger: str = "cron",
    force: bool = False,             # holiday/weekend guard'ı atla (manuel backfill)
) -> int:                            # process exit code: 0 ok/skip, 1 fail
    """Tek sarmalayıcı: holiday-guard → lock → upstream-check → job_runs stamp →
    retry/backoff → timeout → finish stamp → (opsiyonel) telegram alert."""
```

Adım adım:
1. **Holiday/weekend guard.** `is_trading_day(today)` False ise (hafta sonu veya
   BIST tatili) ve `force` değilse: günlük işler (prices/foreign/signals) **no-op**,
   `job_runs`'a yazmadan exit 0. Haftalık/aylık işler kendi cron gününde zaten
   tatil değilse koşar; tatile denk gelirse benzer guard (haftalık işler için tatil
   toleransı: bir gün kayma kabul, yazılmaz). Guard `core/clock.py`'ye eklenecek
   `is_trading_day` + `data/seed/bist_holidays.txt` ile (bkz. §6).
2. **Lock.** `fcntl.flock(LOCK_EX|LOCK_NB)`; alınamazsa "already running" log, exit 0.
3. **Upstream check.** `spec.requires` için ops.repository'den kontrol; karşılanmazsa
   `start_run`+`finish_run("skipped", reason)` → alert (ardışık ise) → exit 0.
4. **start_run** (status="running").
5. **Retry döngüsü:** `for attempt in range(spec.retries+1)`: `asyncio.wait_for(
   spec.run(as_of_date), spec.timeout_s)`. Başarı → kır. Hata/timeout → son deneme
   değilse `bump_attempt` + `sleep(min(backoff_base*2**attempt, 300))`.
6. **finish_run** ok/fail. Exception tipini + mesajını + traceback'i log dosyasına.
7. **Alert** (fail veya ardışık-skip eşiğinde, opsiyonel telegram).
8. **Lock release** (with-block), exit code döndür.

`init_db()` wrapper'ın en başında bir kez çağrılır (mevcut işlerin çoğu kendi
`init_db`'sini çağırıyor; wrapper tek sefer çağırıp job fn'leri DB-init varsayar —
ya da job fn idempotent init eder, `init_beanie` tekrar çağrısı zararsız değilse
wrapper tek otorite olur).

### 5.3 CLI montajı

```python
# cli.py (eklenecek)
cron_app = typer.Typer(no_args_is_help=True, help="Cron wrapper: stamped+locked job runner.")
app.add_typer(cron_app, name="cron")

@cron_app.command("run")
def cron_run(job: str, date: str = typer.Option(None), force: bool = False,
             host: str = typer.Option("local")):
    from app.modules.ops.runner import run_job
    raise typer.Exit(asyncio.run(run_job(job, as_of_date=date, host=host, force=force)))

@cron_app.command("list")     # tüm job'ları + son durumlarını yazdır (terminal health)
def cron_list(): ...

@cron_app.command("status")   # tek job'ın son N koşusu (debug)
def cron_status(job: str, n: int = 10): ...
```

Tüm cron tetikleyiciler **sadece** `python -m app.cli cron run <job>` çağırır.
Doğrudan `ingest-prices` vb. elle debugging için kalır (stamp'siz).

---

## 6. SOMUT ARTEFAKTLAR

### 6.1 Yol + log + env

| Amaç          | Yerel (macOS)                                                  | Container (Dokploy)        |
|---------------|---------------------------------------------------------------|----------------------------|
| Run kök dizini| `~/Library/Application Support/quant-v2/`                      | `/data/run/`               |
| Kilitler      | `…/quant-v2/locks/<job>.lock`                                  | `/data/run/locks/<job>.lock` |
| Loglar        | `…/quant-v2/logs/<job>.log` (+ launchd out/err)               | `/data/run/logs/<job>.log` |
| Holiday seed  | `data/seed/bist_holidays.txt` (repo)                          | aynı (image'a baked)       |

`QUANT_RUN_DIR` env ile override edilir (default platforma göre). Telegram alert
için `QUANT_ALERT_TELEGRAM`, `QUANT_TELEGRAM_BOT_TOKEN`, `QUANT_TELEGRAM_CHAT_ID`.

### 6.2 Log rotation

- Uygulama logu: Python `logging.handlers.RotatingFileHandler`, `<job>.log`,
  `maxBytes=5_000_000`, `backupCount=5` (job başına ~30 MB tavan). Wrapper logger'ı
  kurar; iş çıktısı + hata + traceback buraya.
- launchd `StandardOutPath`/`StandardErrorPath` ayrı dosyalar → bunlar **append**
  eder, rotation yok; küçük tutmak için wrapper STDOUT'u kısa tutar (tek satır
  özet) ve detayı RotatingFileHandler'a yazar. İstenirse `newsyslog` ile döndürülür
  (aşağıda opsiyonel snippet).

### 6.3 Holiday & hafta sonu farkındalığı

`core/clock.py`'ye eklenir:
```python
def load_holidays() -> set[date]:        # data/seed/bist_holidays.txt (YYYY-MM-DD/satır)
def is_trading_day(d: date) -> bool:     # weekday 0-4 AND d not in load_holidays()
def previous_trading_day(d: date) -> date
```
`bist_holidays.txt` elle bakımlı (yılda ~bir kez, BIST resmi tatil takvimi). Wrapper
guard (§5.2 adım 1) bunu kullanır. **Düşük bakım:** dosya boşsa yalnız hafta sonu
guard'ı (weekday) çalışır — tatil günü cron koşar ama yfinance boş/aynı veri döner,
idempotent upsert zarar vermez; bu yüzden tatil dosyası "nice-to-have", kritik değil.

### 6.4 macOS launchd plist (yerel) — örnek: günlük `prices`

`~/Library/LaunchAgents/tr.anilsahin.quant.prices.plist`:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>            <string>tr.anilsahin.quant.prices</string>
  <key>WorkingDirectory</key> <string>/Users/ppp/quant-v2/backend</string>
  <key>ProgramArguments</key>
  <array>
    <string>/Users/ppp/.local/bin/uv</string>   <!-- which uv -->
    <string>run</string><string>python</string><string>-m</string>
    <string>app.cli</string><string>cron</string><string>run</string>
    <string>prices</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>TZ</key><string>Europe/Istanbul</string>
    <key>QUANT_MONGO_URI</key><string>mongodb://localhost:27017</string>
    <key>QUANT_MONGO_DB</key><string>quant_v2</string>
  </dict>
  <!-- Hafta içi 18:30 IST; hafta sonu plist'i yok, wrapper guard ayrıca korur -->
  <key>StartCalendarInterval</key>
  <array>
    <dict><key>Weekday</key><integer>1</integer><key>Hour</key><integer>18</integer><key>Minute</key><integer>30</integer></dict>
    <dict><key>Weekday</key><integer>2</integer><key>Hour</key><integer>18</integer><key>Minute</key><integer>30</integer></dict>
    <dict><key>Weekday</key><integer>3</integer><key>Hour</key><integer>18</integer><key>Minute</key><integer>30</integer></dict>
    <dict><key>Weekday</key><integer>4</integer><key>Hour</key><integer>18</integer><key>Minute</key><integer>30</integer></dict>
    <dict><key>Weekday</key><integer>5</integer><key>Hour</key><integer>18</integer><key>Minute</key><integer>30</integer></dict>
  </array>
  <key>ThrottleInterval</key>   <integer>300</integer>
  <key>RunAtLoad</key>          <false/>
  <key>StandardOutPath</key>    <string>/Users/ppp/Library/Application Support/quant-v2/logs/prices.out.log</string>
  <key>StandardErrorPath</key>  <string>/Users/ppp/Library/Application Support/quant-v2/logs/prices.err.log</string>
</dict>
</plist>
```
Yükleme: `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/tr.anilsahin.quant.prices.plist`
(eski `launchctl load` yerine). Liste: `launchctl list | grep quant`. Elle test:
`launchctl kickstart -k gui/$(id -u)/tr.anilsahin.quant.prices`.

> **9 ayrı plist** (her job bir dosya) — `StartCalendarInterval` cron-değil; haftalık
> iş tek dict (Weekday+Hour+Minute), çeyreklik için ay-kısıtı plist'te yok →
> çeyreklik işler için ayın 1'inde koşan bir plist + wrapper içinde "ay ∈ {1,4,7,10}
> değilse skip" guard'ı (ya da plist `Month` alanı; macOS `Month` destekler). Düşük
> sayıda iş olduğundan elle yönetilebilir; üretim asıl olarak Dokploy/cron.

`bist_holidays.txt` örnek içerik (seed):
```
# BIST resmi tatilleri — yılda bir güncelle
2026-01-01
2026-04-23
2026-05-01
2026-05-19
...
```

### 6.5 Prod — Dokploy / container cron

İki seçenek, **B önerilir**:

**(A) Konteyner içi crontab** (cron job'ları image'a baked, `backend` servisinde).
`deploy/crontab` (UTC):
```cron
# m h dom mon dow  command   (TZ=UTC; container env TZ=UTC)
30 15 * * 1-5  cd /app/backend && uv run python -m app.cli cron run prices           --host dokploy >> /data/run/logs/cron.log 2>&1
40 15 * * 1-5  cd /app/backend && uv run python -m app.cli cron run foreign-snapshot --host dokploy >> /data/run/logs/cron.log 2>&1
55 15 * * 1-5  cd /app/backend && uv run python -m app.cli cron run signals          --host dokploy >> /data/run/logs/cron.log 2>&1
0  4 * * 6     cd /app/backend && uv run python -m app.cli cron run fundamentals     --host dokploy >> /data/run/logs/cron.log 2>&1
0  5 * * 0     cd /app/backend && uv run python -m app.cli cron run isy-capital      --host dokploy >> /data/run/logs/cron.log 2>&1
0  6 1 1,4,7,10 * cd /app/backend && uv run python -m app.cli cron run isy-financials --host dokploy >> /data/run/logs/cron.log 2>&1
5  6 1 1,4,7,10 * cd /app/backend && uv run python -m app.cli cron run bank-ratios    --host dokploy >> /data/run/logs/cron.log 2>&1
0  4 * * 0     cd /app/backend && uv run python -m app.cli cron run backtest         --host dokploy >> /data/run/logs/cron.log 2>&1
0  7 1 * *     cd /app/backend && uv run python -m app.cli cron run calibrate        --host dokploy >> /data/run/logs/cron.log 2>&1
```
Bunu çalıştırmak için **ayrı bir `cron` servisi** (aynı image, `command: ["crond","-f","-l","8"]`)
`deploy/docker-compose.prod.yml`'ye eklenir (web `backend` servisini meşgul etmesin):
```yaml
  cron:
    build: { context: .., dockerfile: backend/Dockerfile }
    restart: unless-stopped
    environment:
      QUANT_MONGO_URI: mongodb://mongo:27017
      QUANT_MONGO_DB: quant_v2
      TZ: UTC
      QUANT_RUN_DIR: /data/run
      QUANT_ALERT_TELEGRAM: "1"
      QUANT_TELEGRAM_BOT_TOKEN: ${TELEGRAM_BOT_TOKEN:-}
      QUANT_TELEGRAM_CHAT_ID: ${TELEGRAM_CHAT_ID:-}
    volumes: [ run_data:/data/run ]          # loglar + kilitler kalıcı
    depends_on: [ mongo ]
    # Dockerfile'a: COPY deploy/crontab /etc/crontabs/root  (alpine) veya crontab kur
# volumes: + run_data:
```

**(B) Dokploy Scheduled Jobs** (panel/ "Schedules" — her job ayrı zamanlanmış
görev, aynı image'da tek komut koşar). Dokploy UI'da iş başına:
- Name: `quant-prices` · Schedule (cron, UTC): `30 15 * * 1-5` ·
  Command: `uv run python -m app.cli cron run prices --host dokploy` · Service: `quant_v2_backend`.
- Diğer 8 job için aynı kalıp (yukarıdaki UTC tablosu). Bu, in-container crond'a
  gerek bırakmaz, loglar Dokploy job geçmişinde + `job_runs`'ta görünür. **Tercih
  edilen**, çünkü ayrı servis/crond bakımı yok, Dokploy zaten zamanlamayı yönetir.

> Mongo'ya bağımlılık: cron job'ları `mongo` ayağa kalkmışken koşmalı. Dokploy
> Scheduled Job'lar host'tan tetiklenir; `init_db` bağlanamazsa wrapper fail stamp'ler
> + alert → bu da izlenebilir (kırmızı). Container TZ=UTC bilerek (tablo UTC).

### 6.6 (Opsiyonel) newsyslog rotation, yerel

`/etc/newsyslog.d/quant-v2.conf`:
```
# logfile                                                   owner:group  mode count size  when  flags
/Users/ppp/Library/Application Support/quant-v2/logs/*.log  ppp:staff    644  7     5120  *     GZ
```
Gerekli değil (RotatingFileHandler app loglarını zaten döndürür); yalnız launchd
out/err dosyaları büyürse.

---

## 7. SÜRDÜRÜLEBİLİRLİK (düşük bakım)

- **`job_runs` TTL.** Sınırsız büyümesin: ya Mongo TTL index
  (`expireAfterSeconds=90*86400` `started_at` üstünde) ya da haftalık `backtest`
  job'unun sonunda 90 günden eski `job_runs` sil (tek satır repository). 90 gün
  Data Health trendine fazlasıyla yeter. (Not: TTL index eklenirse §4.1'deki
  `started_at` index'i `expireAfterSeconds` ile tanımlanır.)
- **`backtest_runs` / `calibration_runs` budama.** Her koşu yeni doc yazar; izleme
  "son"a bakar. Aylık bir bakım job'u (ya da backtest job sonu) son ~12
  `backtest_runs` ve son ~6 `calibration_runs` dışını silebilir. Düşük öncelik;
  bu doc'ta öneri olarak bırakıldı, varsayılan kapalı.
- **Log boyutu.** RotatingFileHandler (5MB×5, job başına) + opsiyonel newsyslog →
  toplam log ~birkaç yüz MB tavan, kendiliğinden döner.
- **Kilit dosyaları.** Sıfır boyutlu, kalıcı; temizlik gerekmez.
- **Holiday dosyası.** Yılda bir elle güncelle; boş bırakılırsa sadece hafta sonu
  guard'ı kalır (sistem yine güvenli, idempotency tatil tekrarını yutar).
- **Alert gürültüsü.** Telegram yalnız fail/ardışık-skip + kar-yağmuru bastırma
  (§3) → günlük sessizlik, sorun olunca tek/az mesaj.
- **Tek giriş noktası** = tek yerde stamp/lock/retry/timeout/log mantığı; yeni job
  eklemek = `JOBS` registry'ye bir satır + bir cron/plist. Bakım yüzeyi minimal.

---

## 8. UYGULAMA SIRASI (ileride, bu doc kapsamı DIŞINDA)

1. `modules/ops/` : `models.JobRun` + `repository` (start/finish/last/consecutive) +
   `jobs.JOBS` + `runner.run_job`. `JobRun`'ı `core/db.DOCUMENT_MODELS`'e ekle.
2. `core/clock.py` : `is_trading_day`/`load_holidays`/`previous_trading_day` +
   `data/seed/bist_holidays.txt`.
3. `cli.py` : `cron` typer alt-uygulaması (`run`/`list`/`status`).
4. `ops/notify.py` : best-effort Telegram (env-gated).
5. Artefaktlar: launchd plist'ler (yerel) **veya** Dokploy Scheduled Jobs (prod).
6. `data_health` (sibling task) ops.repository sorgularını tüketir → yeşil/amber/kırmızı.
7. Test: `runner` için DB'siz unit testler (lock alınınca skip; upstream fail →
   skipped; timeout → fail), `is_trading_day` için tatil/hafta sonu testi.

**Verify kriterleri:** `cron run prices` iki kez paralel → ikincisi "already
running"; `signals` `prices` fail iken → `job_runs` `skipped`; tatil günü günlük
job → no-op + kayıt yok; Data Health paneli her job için doğru renk + son-run/başarı.
