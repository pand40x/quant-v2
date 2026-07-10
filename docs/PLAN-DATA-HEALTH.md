# PLAN — Veri Sağlığı Modülü (`data_health`)

> **Durum:** TASARIM. Bu doküman *uygulanmaz*; tek teslimat bu plan dosyasıdır.
> Amaç: her veri kaynağının taze, kapsamlı, şema-içi ve PIT-tutarlı olduğunu
> tek bakışta gösteren, modüler-monolith disiplinine uyan bir **Veri Sağlığı**
> modülü + API + frontend sayfası tasarlamak.

Hedef kullanıcı: tek kişi (sen). Soru: *"Bugün taradığım veri güvenilir mi?
Hangi kaynak bayatladı? Hangi hisse kapsam dışı kaldı? Cron dün koştu mu?"*

---

## 0. Tasarım ilkeleri (invariant'lara uyum)

1. **Mongo yalnızca `repository.py`'de.** `checks.py` saf: enjekte edilen veri
   üzerinde çalışır, hiçbir I/O import etmez → DB'siz unit-test. (ARCHITECTURE.md
   kural 1-2.) Bu, `domain/`'in I/O importlamama kuralının modül-içi yansıması.
2. **Determinizm.** Tüm bulgular sabit sırada üretilir; sıralama tie-break
   `(source_id)` / `(check_id)`. (invariant 6.)
3. **PIT şeffaflığı.** `available_at` / `release_date` / `event_date` damgaları
   *yüzeye çıkarılır* — hem rapor JSON'unda hem de bir PIT-sanity check'i olarak.
   Health modülü look-ahead *üretmez*: yalnızca okur ve raporlar (read-only).
4. **Health modülü sistemin geri kalanına bağımlı, tersi değil.** `data_health`,
   `strategy.builtin.MOMENTUM_BREAKOUT`'tan faktör→kaynak eşlemesini ve
   `universe.seed.scoring_universe()`'ten evreni *okur*; hiçbir mevcut modül
   `data_health`'i import etmez. Tek yönlü bağımlılık.
5. **Yan etki yok.** Tüm okumalar salt-okunur; hiçbir koleksiyona yazmaz.
   (Cron koşu kaydı `job_runs`'ı kardeş görev yazar; biz sadece okuruz.)
6. **`None ≠ 0`.** Bir check değerlendirilemezse (veri yok) sonucu `SKIPPED`/
   `UNKNOWN`'dur, sahte `green` değil. Algoritma `None` disiplininin ayniyeti.

---

## 1. KAYNAK REGİSTRY'si (per-source registry)

Saf veri yapısı (`models/registry.py`), DB'siz. Her kaynak için: ad, koleksiyon(lar),
beslediği algo/faktörler, ingest CLI komutu, tazelik beklentisi ve eşikler.

> **Eşik semantiği** — `freshness`: en güncel kaydın bugüne göre yaşı (gün).
> `green ≤ amber_after`; `amber_after < x ≤ red_after` → amber; `> red_after` → red.
> Hafta sonu/tatil toleransı için fiyat eşikleri 4 gün (Cuma→Pazartesi + 1 pay).

| source_id        | Ad (TR)                | Koleksiyon(lar)                              | Beslediği faktör / kullanım                                                                 | Ingest CLI                          | Tazelik beklentisi      | green | amber | red  |
|------------------|------------------------|----------------------------------------------|--------------------------------------------------------------------------------------------|-------------------------------------|-------------------------|-------|-------|------|
| `prices`         | Fiyatlar (yfinance)    | `prices`                                     | 8 scoring algosu + regime + vol_filter + tüm momentum/RSI/52h; XU100, USDTRY, SYNTH_*       | `ingest-prices` / `bootstrap`       | Günlük (işgünü)         | ≤4g   | ≤7g   | >7g  |
| `fundamentals`   | Temel (yfinance)       | `fundamentals`                               | piotroski_fscore, quality_value_momentum (banka/sigorta hariç)                             | `ingest-fundamentals`               | Çeyreklik (~90g gecikme)| ≤120g | ≤220g | >220g|
| `analyst`        | Analist konsensüs      | `analyst_data`                               | analyst_consensus (yfinance **veya** İş Yatırım ONERI/HEDEF_FIYAT)                          | `ingest-fundamentals` + `ingest-isyatirim` | Haftalık-aylık snapshot | ≤14g  | ≤45g  | >45g |
| `isy_financials` | İş Yatırım MaliTablo   | `isyatirim_financials`                       | piotroski_fscore, quality_value_momentum (BIST-native, parent NI; yfinance'e tercih edilir)| `ingest-isyatirim`                  | Çeyreklik (~75g gecikme)| ≤120g | ≤220g | >220g|
| `foreign`        | Yabancı oran snapshot  | `foreign_ratio_history`                      | foreign_flow (gözlem; canlı snapshot + ileri-biriktirme)                                    | `ingest-isyatirim` + `backfill-foreign` | Günlük snapshot      | ≤4g   | ≤10g  | >10g |
| `capital_events` | Sermaye olayları       | `capital_events`                             | dilution_flag (PIT-güvenli, event_date damgalı)                                            | `ingest-isyatirim`                  | Olay-bazlı (aylık tara) | ≤45g  | ≤90g  | >90g |
| `bank_ratios`    | Banka rasyoları (TBB/İşY)| `bank_quarterly_ratios`                     | bank_quality (yalnız Banka sektörü)                                                         | `ingest-bank-ratios`                | Çeyreklik (~75g gecikme)| ≤120g | ≤220g | >220g|
| `sectors`        | Sektör haritası (seed) | `sectors`                                    | Tüm pipeline (sektör eşlemesi, evren, sektör-cap, SYNTH endeks); EXCLUDED/BLACKLIST mantığı | `bootstrap` (seed)                  | Statik (seed)           | —     | —     | —¹   |
| `index_membership`| BIST-100 üyeliği (seed)| `index_membership`                          | BIST-100 referans üyeliği; geniş tarama yaşam döngüsü değildir                              | `bootstrap` (seed)                  | Statik (seed)           | —     | —     | —¹   |
| `listing_periods` | Kotasyon yaşam döngüsü  | `listing_periods`                           | Resmî ilk işlem/kot dışı tarihiyle point-in-time geniş evren                                | `ingest-listings`                   | Statik/resmî            | —     | ✅    | —¹   |
| `signals`        | Sinyaller (çıktı)      | `signals`                                    | API çıktısı / canlı tarama (pipeline'ın ürettiği)                                           | `compute-signals`                   | Günlük (işgünü)         | ≤4g   | ≤7g   | >7g  |
| `backtest_runs`  | Backtest koşusu (çıktı)| `backtest_runs`                              | Backtest Raporu sayfası                                                                     | `backtest`                          | Manuel/haftalık         | ≤30g  | ≤90g  | >90g |
| `calibration_runs`| Kalibrasyon (çıktı)   | `calibration_runs`                           | Backtest sayfası güven bölümü                                                               | `calibrate`                         | Manuel/seyrek           | (raporla, eşiksiz)      |||

> ¹ **Statik seed kaynakları** (sectors, index_membership): tazelik eşiği *yok*
> (yaş anlamsız). Bunlar yalnızca **existence + coverage + schema** check'lerine
> girer; freshness check `SKIPPED` döner. Bayatlık kavramı uygulanmaz.

**Registry kayıt tipi** (`models/registry.py`, saf dataclass):

```python
@dataclass(frozen=True, slots=True)
class FreshnessPolicy:
    amber_after_days: int      # > bu kadar gün → en az amber
    red_after_days: int        # > bu kadar gün → red
    static: bool = False       # seed kaynak: freshness atlanır

@dataclass(frozen=True, slots=True)
class SourceSpec:
    id: str                    # "prices"
    name_tr: str               # "Fiyatlar (yfinance)"
    collections: tuple[str, ...]
    feeds: tuple[str, ...]     # ("momentum_12_1", "vol_filter", ...) veya ("pipeline",)
    ingest_cmd: str            # "uv run python -m app.cli ingest-prices"
    freshness: FreshnessPolicy | None  # None → çıktı/manuel, eşiksiz raporlanır
    role: str                  # "input" | "output" | "seed"
    pit_field: str | None      # "available_at" | "release_date" | "event_date" | "date" | None

REGISTRY: tuple[SourceSpec, ...] = (...)  # yukarıdaki tabloyla birebir
```

`feeds` değerleri `strategy.builtin.MOMENTUM_BREAKOUT`'taki algo id'leriyle
*birebir* tutulur; böylece "bu kaynak hangi faktörü besliyor" tek doğruluk
kaynağından (registry) gelir ve drift etmez.

---

## 2. CHECK KATALOĞU (check catalog)

Her check **saf bir fonksiyon**: `(çekilmiş veri özeti) -> Finding`. Mongo'ya
dokunmaz. `repository.py` veriyi toplar (`SourceProbe`), `checks.py` yorumlar,
`service.py` birleştirir.

**Statü yükseltme kuralı:** Her check yalnızca aşağıda "Yükseltebildiği statü"
sütununda yazan statüleri döndürebilir. Kaynağın statüsü = check'lerinin en kötüsü
(`red > amber > green > unknown`-ama-aşağıdaki rollup'a bak).

| #  | check_id              | Ne ölçer                                                                                  | Eşik / kural                                                                                          | Yükseltebildiği statü        |
|----|-----------------------|------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------|------------------------------|
| C1 | `existence`           | Koleksiyon var ve > 0 belge                                                               | count==0 → RED; >0 → GREEN                                                                            | GREEN / RED                  |
| C2 | `coverage`            | Skorlanan evrene (~259) göre kaç sembol kapsanıyor                                        | oran ≥0.95 GREEN; ≥0.80 AMBER; <0.80 RED (kaynağa özgü hedef evrenle, bkz. aşağı)                    | GREEN / AMBER / RED          |
| C3 | `freshness`           | En güncel tarih bugüne göre kaç gün eski                                                  | registry eşikleri (green/amber/red); statik kaynakta SKIPPED                                          | GREEN / AMBER / RED / SKIPPED|
| C4 | `schema_range`        | Alan değerleri makul aralıkta (örnekleme/agregasyon)                                      | aralık-dışı oranı: 0 GREEN; ≤%2 AMBER; >%2 RED (bkz. aralık tablosu)                                 | GREEN / AMBER / RED          |
| C5 | `pit_present`         | PIT damgası dolu (`available_at`/`release_date`/`event_date`/`date`)                      | null oranı 0 GREEN; ≤%5 AMBER; >%5 RED; kaynakta pit_field yoksa SKIPPED                              | GREEN / AMBER / RED / SKIPPED|
| C6 | `pit_sanity`          | `available_at` gelecekte değil **ve** `period_end ≤ available_at` (ya da `release_date`)  | herhangi ihlal → RED (look-ahead riski); 0 ihlal GREEN; pit_field yoksa SKIPPED                       | GREEN / RED / SKIPPED        |
| C7 | `missing_factor_rate` | Her algo için: skorlanabilir evrende kaç sembolde girdi eksik → faktör None              | None oranı ≤ beklenen+%10 GREEN; ≤ beklenen+%25 AMBER; üstü RED (beklenen = sektör-dışlama tabanı)   | GREEN / AMBER / RED          |
| C8 | `cross_validation`    | İş Yatırım vs yfinance: `total_assets` & `net_income` medyan |Δ| (ortak semboller)        | medyan rel-fark ≤%10 GREEN; ≤%25 AMBER; >%25 RED; <5 ortak sembol SKIPPED                            | GREEN / AMBER / RED / SKIPPED|
| C9 | `job_run`             | İlgili cron işi son ne zaman koştu/başarılı oldu (`job_runs` koleksiyonu)                 | son başarı ≤ taze-eşiği GREEN; son koşu fail VEYA başarı>eşik AMBER; hiç kayıt yok / >2× eşik RED     | GREEN / AMBER / RED / UNKNOWN|

### 2a. Coverage hedef evrenleri (C2)

Coverage payda'sı kaynağa göre değişir — her kaynak tüm evreni beslemez:

- `prices`: payda = `scoring_universe()` + `{XU100, USDTRY}` + her sektör için `SYNTH_*`.
- `fundamentals`, `isy_financials`: payda = `scoring_universe()` **eksi**
  `EXCLUDED_SECTORS={"Banka","Sigorta"}` (bu kaynaklar zaten bankayı dışlar →
  banka eksikliği hata sayılmaz).
- `analyst`: payda = `scoring_universe()` eksi `EXCLUDED_SECTORS` (yfinance) — ama
  İş Yatırım analist eklediğinden bilgi amaçlı; eşik AMBER'da yumuşak.
- `foreign`, `capital_events`: payda = `scoring_universe()` (tüm evren).
- `bank_ratios`: payda = `sectors`'ta sektörü `"Banka"` olan semboller (10 banka).
  259 değil — banka evreni. (Sigorta hariç; bank_quality yalnız Banka.)
- `signals`: payda = `scoring_universe()`.

> Coverage check'i `expected_symbols` (kaynağa özgü payda) ve `present_symbols`
> (probe'tan gelen distinct sembol kümesi) ile çalışır; ikisi de saf girdi.

### 2b. Şema/aralık sınırları (C4)

| Kaynak           | Alan                         | Makul aralık                          | Not                                              |
|------------------|------------------------------|---------------------------------------|-------------------------------------------------|
| `prices`         | open/high/low/close/adj_close| `> 0`                                 | ≤0 fiyat → bozuk                                |
| `prices`         | high ≥ low, high ≥ close ≥ low| OHLC tutarlılığı                      | ihlal → bozuk bar                              |
| `prices`         | volume                       | `≥ 0`                                 | negatif hacim olamaz                            |
| `prices`         | son bar tarihi               | gelecekte değil                       | clock disiplini                                |
| `foreign`        | foreign_ratio                | `0 ≤ x ≤ 100`                         | % değer                                        |
| `foreign`        | chg_1w / chg_1m              | `-100 ≤ x ≤ 100`                      | bps/pp değişim, aşırı uçlar şüpheli            |
| `fundamentals` / `isy_financials` | total_assets   | `> 0`                                 | negatif/sıfır aktif olamaz                      |
| `fundamentals` / `isy_financials` | current_ratio (CA/CL) | `0 < x < 100`                  | (türetilmiş) makullük                          |
| `bank_ratios`    | car_ratio                    | `0 < x < 1` (fraction; ~0.08–0.40)    | TBB %→fraction normalize edilmiş               |
| `bank_ratios`    | npl_ratio                    | `0 ≤ x < 1` (~0.0–0.20)               | fraction                                       |
| `bank_ratios`    | roe / roa                    | `-1 < x < 2` / `-0.2 < x < 0.2`       | fraction; aşırı uç → birim hatası şüphesi      |
| `bank_ratios`    | nim, cost_to_income          | `0 < x < 1`                           | fraction                                       |
| `analyst`        | target_mean, last_price      | `> 0`                                 |                                                |
| `analyst`        | upside (target/price-1)      | `-0.9 < x < 5.0`                      | türetilmiş; >+%500 şüpheli                     |
| `analyst`        | n_analysts                   | `≥ 0` veya null (İşY null bırakır)    | null kabul                                     |
| `capital_events` | rights/bonus/cash ratios     | `0 ≤ x ≤ 1000` (%)                    | aşırı → parse hatası şüphesi                    |

> **PE/ROE türev sınırları:** PE/ROE doğrudan saklanmıyor; ROE banka rasyolarında
> fraction. C4, ROE/ROA için fraction-aralık (yukarıda) uygular. PE türetilirse
> (ileride) `0 < PE < 200` makullük eşiği önerilir — şimdilik kapsam dışı, not düşüldü.

### 2c. Missing-factor rate (C7) beklenen-taban mantığı

Her gözlem/scoring algosunun yapısal olarak dışladığı semboller var; bunlar
"eksik" sayılmamalı. `checks.py` beklenen-tabanı şöyle hesaplar (saf, registry'den):

- `piotroski_fscore`, `quality_value_momentum`: Banka+Sigorta dışlanır → taban =
  `|EXCLUDED ∩ evren| / |evren|`. Ek olarak `<2 fiscal year` olan sembol None döner.
- `bank_quality`: yalnız Banka → taban = `1 - |Banka| / |evren|` (banka-dışı hepsi None; bu normal).
- `foreign_flow`: snapshot olmayan sembol None.
- `analyst_consensus`: target_mean olmayan sembol None.
- `dilution_flag`: olay yoksa **None değil, 100 (clean)** → bu algo için
  "missing" ≈ 0; check bunu bilir ve düşük None oranını GREEN sayar.
- 8 scoring algosu: fiyat yetersizse None (yeni-listelenen/az-veri). Taban ≈ 0;
  yüksek None oranı = fiyat verisi sorunu → RED.

Check, **gerçekleşen None oranı − yapısal-taban** farkını eşiğe vurur. Bu fark,
*"veri eksikliği yüzünden"* kaybedilen kapsamı izole eder.

### 2d. Cross-validation (C8)

İş Yatırım (`isyatirim_financials`) vs yfinance (`fundamentals`) — son ortak
fiscal_year için, ortak semboller üzerinde:

```
rel_diff(field) = median_over_common( |isy.field − yf.field| / max(|yf.field|, ε) )
```

`total_assets` ve `net_income` için ayrı raporlanır. Yüksek drift = bir kaynakta
ölçek/parite/parent-vs-konsolide hatası sinyali (CLAUDE.md: İşY parent NI tercih
edilir, ama büyük sapma yine de bayrak). `<5` ortak sembol → istatistik anlamsız,
SKIPPED. **Not:** Bu check İşY'yi değil *tutarlılığı* ölçer; "doğru" kaynağı
seçmez, sadece sapmayı yüzeye çıkarır.

---

## 3. "HANGİ VERİ SAĞLANIYOR" MANİFESTOSU (human-readable manifest)

API hem makine-okunur rapora (`/api/health/data`) hem de bu insan-okunur özete
(`/api/health/manifest`, ya da raporun içinde `manifest` alanı) sahiptir. Frontend
"Veri Sağlığı" sayfasının üstünde açılır bir "Sağlanan Veri" paneli olarak gösterilir.

Manifesto, registry'den **türetilir** (elle yazılmaz → drift etmez):

```
SAĞLANAN VERİ — BIST Quant Tarayıcı
====================================
PİYASA
  • Fiyatlar (yfinance)        prices                    günlük OHLCV; 259 hisse + XU100 + USDTRY + SYNTH_<sektör>
                               → 8 momentum/trend faktörü, regime, vol_filter
TEMEL
  • Temel (yfinance)           fundamentals              yıllık bilanço/gelir/nakit (banka·sigorta hariç)
                               → Piotroski F-Skor, Kalite-Değer-Momentum
  • İş Yatırım MaliTablo       isyatirim_financials      BIST-native yıllık, ana-ortaklık NI, PIT (available_at)
                               → Piotroski, KDM (yfinance'e tercih edilir)
ANALİST
  • Analist konsensüs          analyst_data              hedef fiyat + öneri (yfinance veya İş Yatırım)
                               → Analist Konsensüsü
BIST-ÖZGÜ
  • Yabancı oran snapshot      foreign_ratio_history     günlük yabancı-takas %; chg_1w/1m
                               → Yabancı Akışı (gözlem)
  • Sermaye olayları           capital_events            bedelli/bedelsiz/temettü (event_date PIT)
                               → Sermaye Sulandırma bayrağı (gözlem)
  • Banka rasyoları            bank_quarterly_ratios     SYR/NPL/ROE/NIM/maliyet (TBB + İşY UFRS)
                               → Banka Kalitesi (yalnız Banka)
EVREN (seed, statik)
  • Sektör haritası            sectors                   sembol→sektör; BLACKLIST/EXCLUDED mantığı
  • BIST-100 üyeliği           index_membership          referans endeks üyeliği
  • Kotasyon yaşam döngüsü     listing_periods           point-in-time geniş evren çözümü
ÇIKTI
  • Sinyaller                  signals                   günlük skor/etiket/veto/sizing
  • Backtest / Kalibrasyon     backtest_runs / calibration_runs

PIT damgaları: financials available_at (=period_end+75g İşY / +90g yfinance),
capital_events event_date, foreign snapshot date. Look-ahead'e yalnız bunlar girer.
Yabancı-oran *cari* değerdir (gerçek tarihçe yok) → foreign_flow gözlemdir.
Banka/sigorta gözlem faktörleri (point-in-time eksikliği) scoring'e GİRMEZ.
```

> Manifesto string'i değil **yapı** olarak döner (gruplar→kaynaklar); frontend
> render eder. Yukarısı yalnızca okunabilir önizleme.

---

## 4. MODÜL ŞEKLİ (module shape)

### 4a. Backend dosya listesi (kesin)

```
backend/app/modules/data_health/
├── __init__.py
├── models/
│   ├── __init__.py
│   ├── registry.py        # SourceSpec, FreshnessPolicy, REGISTRY (saf, yukarıdaki tablo)
│   └── report.py          # Status, Finding, SourceHealth, HealthReport (saf pydantic/dataclass)
├── checks.py              # SAF check fonksiyonları: (probe) -> list[Finding]. I/O YOK.
├── repository.py          # TÜM Mongo okuması: probe'ları toplar (latest dates, counts, samples)
└── service.py             # repository.probe_all() → checks → HealthReport agregasyonu
```

> `job_runs` okuması: kardeş görev `job_runs` koleksiyonu + (muhtemelen)
> `app/modules/ops/` veya benzeri bir repository sağlayacak. Eğer o modül
> `read_job_runs()` sunarsa onu import ederiz; sunmazsa `data_health/repository.py`
> içinde küçük bir `latest_job_runs()` okuması (yine repository sınırında) ekleriz.
> **Varsayım:** `job_runs` belgesi `{job, started_at, finished_at, status, rows, error}`.
> Hangi cron işi hangi kaynağa map'lenir → registry'ye `job: str | None` alanı
> eklenir (örn. `prices→"ingest-prices"`, `fundamentals→"ingest-fundamentals"`,
> `isy_financials/foreign/capital→"ingest-isyatirim"`, `signals→"compute-signals"`).

### 4b. Saf domain tipleri (`models/report.py`)

```python
class Status(str, Enum):
    GREEN = "green"; AMBER = "amber"; RED = "red"; UNKNOWN = "unknown"; SKIPPED = "skipped"

@dataclass(frozen=True, slots=True)
class Finding:
    check_id: str           # "freshness"
    status: Status
    summary_tr: str         # "En güncel fiyat 2 gün önce (eşik 4g)"
    metric: float | None = None     # ham ölçüm (yaş günü, oran, drift...)
    detail: dict | None = None      # {"latest": "2026-05-30", "threshold_days": 4}

@dataclass(frozen=True, slots=True)
class SourceHealth:
    source_id: str
    name_tr: str
    role: str               # input | output | seed
    status: Status          # findings rollup'ı (en kötü)
    collections: list[str]
    feeds: list[str]
    ingest_cmd: str
    last_updated: str | None        # en güncel tarih, ISO (yoksa None)
    coverage_pct: float | None      # 0..1 (yoksa None)
    expected_n: int | None
    present_n: int | None
    pit_field: str | None
    last_job: JobRunView | None     # son cron koşusu (varsa)
    findings: list[Finding]

@dataclass(frozen=True, slots=True)
class JobRunView:
    job: str
    started_at: str | None
    finished_at: str | None
    status: str             # "success" | "error" | "running"
    rows: int | None
    error: str | None

@dataclass(frozen=True, slots=True)
class HealthReport:
    generated_at: str       # ISO
    overall: Status         # rollup (bkz. §5)
    counts: dict[str, int]  # {"green": 6, "amber": 2, "red": 1, ...}
    scoring_universe_n: int
    sources: list[SourceHealth]   # registry sırasında, deterministik
    manifest: list[ManifestGroup] # §3 yapısı (registry'den türetilmiş)
```

### 4c. Repository — toplanan "probe" (`repository.py`)

`repository.py` ucuz, deterministik Mongo okumaları yapar (count, max-date,
distinct symbols, küçük örnek/agregasyon) ve **saf** `SourceProbe` döndürür. Ham
belge döndürmez; check'lere yetecek özetler döndürür.

```python
@dataclass(slots=True)
class SourceProbe:
    source_id: str
    exists: bool
    count: int
    present_symbols: frozenset[str]
    latest_date: datetime | None          # en güncel tarih alanı (ts/date/period_end/...)
    range_violations: int                 # C4 aralık-dışı belge sayısı (örneklem/agg)
    range_checked: int                    # C4'te incelenen belge sayısı (payda)
    pit_null: int                         # C5: PIT damgası null sayısı
    pit_future_or_inverted: int           # C6: available_at gelecekte ya da period_end>available_at
    extra: dict                           # kaynağa özgü (örn. cross-val ham medyanları)

# Anahtar imzalar (hepsi async, hepsi repository sınırında):
async def probe_prices() -> SourceProbe: ...
async def probe_simple(spec: SourceSpec) -> SourceProbe: ...   # count + distinct + max(date alanı)
async def probe_financials(spec: SourceSpec) -> SourceProbe: ...   # PIT alanları + aralık
async def probe_bank_ratios() -> SourceProbe: ...
async def probe_foreign() -> SourceProbe: ...
async def cross_val_financials() -> dict: ...   # {"total_assets": rel, "net_income": rel, "n_common": int}
async def latest_job_runs() -> dict[str, JobRunView]: ...   # job → son koşu (job_runs)
async def scoring_universe_symbols() -> frozenset[str]: ...  # universe.seed.scoring_universe() sarmalayıcı
async def sector_map() -> dict[str, str]: ...               # banka/excluded paydaları için
async def probe_all() -> tuple[list[SourceProbe], dict, dict]:  # (probes, cross_val, job_runs)
```

> Mongo verimliliği: count için `estimated_document_count`/`count_documents`,
> max-date için `find_one(sort=[(field,-1)])`, kapsam için `distinct("symbol")`,
> aralık için ya tam tarama (küçük koleksiyonlar) ya aggregation `$match` sayımı
> (prices büyük → `$match` ile aralık-dışı say, full scan değil). Tümü read-only.

### 4d. Saf check katmanı (`checks.py`)

Her fonksiyon `(probe, spec, ctx) -> Finding` veya `-> list[Finding]`; `ctx`
enjekte edilen ortak girdi (today, scoring_universe, sector_map, beklenen-tabanlar).
**Hiçbir import: beanie/pymongo/ağ yok.**

```python
def check_existence(p: SourceProbe) -> Finding: ...
def check_coverage(p: SourceProbe, expected: frozenset[str]) -> Finding: ...
def check_freshness(p: SourceProbe, spec: SourceSpec, today: date) -> Finding: ...
def check_schema_range(p: SourceProbe, spec: SourceSpec) -> Finding: ...
def check_pit_present(p: SourceProbe, spec: SourceSpec) -> Finding: ...
def check_pit_sanity(p: SourceProbe, spec: SourceSpec) -> Finding: ...
def check_missing_factor_rate(scores_summary: dict, expected_base: dict) -> list[Finding]: ...
def check_cross_validation(cross: dict) -> Finding: ...
def check_job_run(job: JobRunView | None, spec: SourceSpec, today: date) -> Finding: ...

def rollup(findings: list[Finding]) -> Status: ...           # en kötü statü (§5)
def build_source_health(p, spec, ctx, job) -> SourceHealth:  # check'leri çağırır, rollup'lar
def expected_universe_for(spec, scoring_universe, sector_map) -> frozenset[str]:  # §2a
```

> `check_missing_factor_rate` girdisi `scores_summary`: en güncel `signals`
> belgelerinden algo başına None/var sayımı (repository hesaplar, saf dict olarak
> geçirilir) + registry'den `expected_base` (§2c). Böylece pipeline'ı tekrar
> koşmadan, mevcut `signals.scores` üzerinden faktör-kapsamı ölçülür.

### 4e. Service — agregasyon (`service.py`)

```python
async def build_health_report(today: date | None = None) -> HealthReport:
    probes, cross, jobs = await repository.probe_all()
    universe = await repository.scoring_universe_symbols()
    sectors = await repository.sector_map()
    scores_summary = await repository.factor_coverage_summary()   # signals.scores'tan
    ctx = CheckContext(today=today or date.today(), universe=universe, sectors=sectors, ...)
    sources = [checks.build_source_health(p, spec, ctx, jobs.get(spec.job))
               for p, spec in _zip_by_id(probes, REGISTRY)]   # registry sırası → deterministik
    # cross_validation tek bir kaynak-üstü finding → isy_financials kaynağına iliştir
    overall = checks.overall_rollup(sources)
    return HealthReport(generated_at=..., overall=overall, sources=sources,
                        manifest=build_manifest(REGISTRY), counts=_count_by_status(sources), ...)
```

`service.py` Mongo'ya *dolaylı* (repository üzerinden) dokunur; karar mantığı
saf `checks`'tedir → service ince kalır, test edilebilirlik checks'te.

### 4f. API katmanı (`app/api/`)

Mevcut desen: `app/api/routes.py` `APIRouter(prefix="/api")`; ayrıca `app.py`'de
top-level `GET /health` (liveness). Veri sağlığı bunu **gölgede bırakmaz** — ayrı
yol: `GET /api/health/data`.

**Yeni dosya:** `app/api/health_routes.py` (mevcut `routes.py`'yi şişirmemek için
ayrı router), `app.py`'de `app.include_router(health_router)` ile kaydedilir.

```python
# app/api/health_routes.py
from fastapi import APIRouter
from app.modules.data_health.service import build_health_report

router = APIRouter(prefix="/api/health")

@router.get("/data")          # tam rapor
async def data_health():
    return _to_json(await build_health_report())

@router.get("/data/{source_id}")   # tek kaynak drill-down (opsiyonel)
async def source_health(source_id: str):
    rep = await build_health_report()
    src = next((s for s in rep.sources if s.source_id == source_id), None)
    if src is None: raise HTTPException(404, f"unknown source {source_id}")
    return _to_json_source(src)

@router.get("/manifest")      # sadece manifesto (hızlı, probe'suz)
async def manifest():
    return {"manifest": build_manifest(REGISTRY)}
```

`_to_json`: dataclass→dict, `Status.value` string'e, tarihler ISO. (routes.py'deki
mevcut `model_dump(exclude={"id"})` + `strftime` deseniyle uyumlu.)

> **Not (liveness çakışması):** Mevcut `GET /health` aynen kalır. Yeni uçlar
> `/api/health/...` altında; isim çakışması yok. Frontend `api.ts`'de
> `healthData: () => getJSON<HealthReport>("/api/health/data")` eklenir.

### 4g. `init_db` etkisi

`job_runs` için Beanie modeli kardeş görevin sorumluluğunda. `data_health` kendi
koleksiyonunu **yazmaz**, dolayısıyla `core/db.py:DOCUMENT_MODELS`'a *yeni model
eklemeye gerek yok* — tüm okuduğu koleksiyonların modelleri zaten kayıtlı. (Eğer
`job_runs` okuması Beanie yerine ham `get_pymongo_collection`/`db["job_runs"]` ile
yapılırsa init gerekmez; tercih bu.) Bu, modülü mevcut wiring'e **sıfır-dokunuş**
yapar (yalnız router include + bir frontend route).

---

## 5. STATÜ MODELİ (status model)

### 5a. Kaynak-içi rollup (`rollup`)
Bir kaynağın statüsü = check'lerinin **en kötüsü**. SKIPPED/UNKNOWN statüyü
düşürmez (nötr): yalnızca GREEN/AMBER/RED sıralanır.

```
priority = {RED:3, AMBER:2, GREEN:1, UNKNOWN:0, SKIPPED:0}
source.status = max(findings, key=priority) ; hiç GREEN/AMBER/RED yoksa → UNKNOWN
```

İstisna: **C1 existence RED ise** kaynak doğrudan RED (diğer check'ler anlamsız,
SKIPPED'a düşülür). **C6 pit_sanity RED ise** (look-ahead riski) kaynak RED'e
sabitlenir — bu en kritik invariant ihlali.

### 5b. Genel rollup (`overall_rollup`)
- Herhangi bir **input/seed** kaynağı RED → **overall RED**.
- RED yok ama ≥1 AMBER (input/seed) → **overall AMBER**.
- Tüm input/seed GREEN (SKIPPED'lar hariç) → **overall GREEN**.
- **Output** kaynakları (signals/backtest/calibration) overall'ı *RED yapmaz*
  ama AMBER'a çekebilir (örn. signals bayatsa "tarama eski" uyarısı). Mantık:
  veri sağlığı = girdi sağlığı; çıktı bayatlığı operasyonel uyarıdır.
- UNKNOWN/SKIPPED overall'ı düşürmez.

### 5c. Cron kancası (`job_runs`)
Her registry kaydının `job` alanı → `job_runs`'taki son kayıt:
- `check_job_run`: son **başarılı** koşu (`status=="success"`) yaşı taze-eşiğinde
  mi? Evet → GREEN. Son koşu `error` VEYA başarı eşiği aştı → AMBER. Hiç kayıt
  yok / `running` çok uzun / başarı >2× eşik → RED. job_field None (seed) → SKIPPED.
- `SourceHealth.last_job` (JobRunView) UI'da "Son koşu: 02.06 ✓ (259 satır)" /
  "Son koşu: 01.06 ✗ timeout" olarak gösterilir.
- Birden çok kaynak aynı job'a map'lenebilir (`ingest-isyatirim` → foreign +
  capital + isy_financials); her biri aynı JobRunView'ı paylaşır.

---

## 6. TEST EDİLEBİLİRLİK (DB-free)

Mevcut desen (`backend/tests/test_*.py`): pytest, fixture enjeksiyonu, DB yok.
Aynı çizgide **yeni dosya:** `backend/tests/test_data_health.py`. Tüm testler
saf `checks.py` + `models` üzerinedir; `repository`/`service` DB gerektirdiğinden
unit-test edilmez (mevcut konvansiyon: repository'ler DB-bağımlı, test dışı).

Fixture yardımcıları: `_probe(**overrides)` (varsayılan sağlıklı `SourceProbe`),
`_spec(**overrides)` (örnek `SourceSpec`), `_ctx(...)` (today + evren + sektör).

### Test vakaları (liste)

**Existence / Coverage**
1. `test_existence_red_when_empty` — count=0 → RED.
2. `test_existence_green_when_present` — count>0 → GREEN.
3. `test_coverage_green_at_full` — present⊇expected (≥%95) → GREEN.
4. `test_coverage_amber_at_85pct` — %85 kapsam → AMBER.
5. `test_coverage_red_below_80pct` — %70 → RED.
6. `test_coverage_payda_excludes_banks_for_fundamentals` — beklenen evren
   Banka/Sigorta'sız; banka eksikliği coverage'ı düşürmez (GREEN).
7. `test_coverage_bank_ratios_uses_bank_universe` — payda = 10 banka, 259 değil.

**Freshness**
8. `test_freshness_green_within_threshold` — 2 günlük fiyat, eşik 4 → GREEN.
9. `test_freshness_amber_between` — 6 gün (4<x≤7) → AMBER.
10. `test_freshness_red_stale` — 10 gün → RED.
11. `test_freshness_skipped_for_static_seed` — sectors (static=True) → SKIPPED.
12. `test_freshness_weekend_tolerance` — Cuma kapanış, "bugün" Pazartesi → 3 gün
    → GREEN (eşik 4 hafta sonu toleransını içerir).

**Schema/range**
13. `test_schema_range_green_when_clean` — 0 ihlal → GREEN.
14. `test_schema_range_amber_small_violation` — ≤%2 aralık-dışı → AMBER.
15. `test_schema_range_red_many_violations` — >%2 → RED.
16. `test_foreign_ratio_out_of_0_100_flags` — foreign_ratio=140 → ihlal sayılır.
17. `test_price_nonpositive_flags` — close≤0 / volume<0 → ihlal.
18. `test_bank_ratio_fraction_bounds` — CAR=17 (fraction değil, %) → aralık-dışı
    (normalize beklenir; ham % → şüpheli).

**PIT**
19. `test_pit_present_green_all_stamped` — pit_null=0 → GREEN.
20. `test_pit_present_amber_some_null` — ≤%5 null → AMBER.
21. `test_pit_present_red_many_null` — >%5 → RED.
22. `test_pit_present_skipped_when_no_pit_field` — prices (pit_field=None) → SKIPPED.
23. `test_pit_sanity_red_future_available_at` — available_at > today → RED.
24. `test_pit_sanity_red_period_end_after_available_at` — period_end>available_at → RED.
25. `test_pit_sanity_green_when_consistent` — period_end≤available_at≤today → GREEN.

**Missing-factor rate**
26. `test_missing_factor_green_at_structural_base` — piotroski None oranı ≈ banka/
    sigorta tabanı → GREEN (yapısal, veri sorunu değil).
27. `test_missing_factor_red_above_base` — fiyat eksikliğinden scoring algosu None
    oranı tabanın çok üstünde → RED.
28. `test_dilution_flag_low_none_is_green` — dilution_flag çoğunlukla 100 (clean),
    None ≈ 0 → GREEN (algo None döndürmediği için).
29. `test_bank_quality_nonbank_none_is_expected` — banka-dışı None'lar taban kabul
    edilir, RED tetiklemez.

**Cross-validation**
30. `test_cross_val_green_small_drift` — medyan rel-fark %5 → GREEN.
31. `test_cross_val_amber_moderate` — %20 → AMBER.
32. `test_cross_val_red_large` — %40 → RED.
33. `test_cross_val_skipped_few_common` — n_common<5 → SKIPPED.

**Job-run (cron kancası)**
34. `test_job_run_green_recent_success` — son success 1g önce → GREEN.
35. `test_job_run_amber_last_failed` — son koşu error → AMBER.
36. `test_job_run_red_no_record` — job_runs'ta kayıt yok → RED.
37. `test_job_run_skipped_seed_no_job` — seed kaynak (job=None) → SKIPPED.

**Rollup**
38. `test_rollup_takes_worst` — {green, amber, green} → AMBER.
39. `test_rollup_existence_red_forces_red` — C1 RED → kaynak RED, gerisi SKIPPED.
40. `test_rollup_pit_sanity_red_forces_red` — look-ahead ihlali kaynağı RED'e sabitler.
41. `test_rollup_skipped_unknown_neutral` — yalnız SKIPPED/UNKNOWN → UNKNOWN, GREEN değil.
42. `test_overall_red_if_any_input_red` — bir input RED → overall RED.
43. `test_overall_amber_if_input_amber_no_red` — input AMBER, RED yok → overall AMBER.
44. `test_overall_output_stale_does_not_force_red` — signals (output) bayat →
    overall en fazla AMBER, RED değil.
45. `test_overall_green_all_inputs_green` — tüm input GREEN (output SKIPPED dahil) → GREEN.

**Determinizm / manifest**
46. `test_sources_in_registry_order` — `report.sources` registry sırasında, sabit.
47. `test_manifest_derived_from_registry` — manifesto grupları registry'deki
    kaynakları eksiksiz kapsar (elle senkron tutma gereği yok).
48. `test_feeds_match_strategy_algos` — registry `feeds` ⊆ MOMENTUM_BREAKOUT
    scoring+observability algo id'leri (drift guard).

---

## 7. FRONTEND — "Veri Sağlığı" sayfası

### 7a. Dosyalar ve wiring
- **Yeni sayfa:** `frontend/src/pages/DataHealthPage.tsx`.
- **Yeni komponent (opsiyonel):** `frontend/src/components/StatusDot.tsx`
  (yeşil/sarı/kırmızı/gri nokta + tr etiket), `SourceCard.tsx`.
- `frontend/src/lib/types.ts`: `Status`, `Finding`, `SourceHealth`, `JobRunView`,
  `HealthReport`, `ManifestGroup` tipleri.
- `frontend/src/lib/api.ts`: `healthData: () => getJSON<HealthReport>("/api/health/data")`.
- `frontend/src/App.tsx`: `<Route path="/veri-sagligi" element={<DataHealthPage/>} />`.
- `frontend/src/components/NavBar.tsx`: yeni `NavLink to="/veri-sagligi"` +
  lucide ikon `Database` (veya `HeartPulse`), TR etiket **"Veri Sağlığı"**.
- Tüm renkler mevcut light+dark Tailwind sınıflarıyla (format.ts'deki emerald/
  amber/rose desenini izle), tr-TR locale (`pct`, `trDate`, `int`), full-width.
- TanStack Query: `useQuery({ queryKey:["health-data"], queryFn: api.healthData })`,
  `staleTime` kısa (ör. 30s) + manuel "Yenile" butonu (refetch).

### 7b. Statü→stil eşlemesi (light + dark)
```
green  → bg-emerald-50 text-emerald-700 border-emerald-200  · nokta bg-emerald-500
amber  → bg-amber-50   text-amber-700   border-amber-200    · nokta bg-amber-500
red    → bg-rose-50    text-rose-700    border-rose-200      · nokta bg-rose-500
unknown/skipped → bg-slate-100 text-slate-500 border-slate-200 · nokta bg-slate-400
(her birinin dark: karşılığı format.ts'deki labelMeta desenini izler)
```
TR statü etiketleri: green="Sağlıklı", amber="Dikkat", red="Sorun",
skipped="Uygulanmaz", unknown="Bilinmiyor".

### 7c. Layout sketch

```
┌──────────────────────────────────────────────────────────────────────────┐
│  Veri Sağlığı                                            [⟳ Yenile]         │
│  Oluşturma: 02.06.2026 14:30 · Skor evreni: 259 hisse                       │
├──────────────────────────────────────────────────────────────────────────┤
│  GENEL DURUM                                                                │
│  ┌────────────┐  ● Sağlıklı: 8   ● Dikkat: 2   ● Sorun: 1                   │
│  │  ● AMBER   │  (genel = en kötü girdi kaynağı; çıktı bayatlığı RED yapmaz)│
│  │  Dikkat    │                                                             │
│  └────────────┘                                                             │
├──────────────────────────────────────────────────────────────────────────┤
│  ▸ Sağlanan Veri (manifesto)  ← açılır panel, registry'den                  │
├──────────────────────────────────────────────────────────────────────────┤
│  KAYNAKLAR  (grid, kaynak başına kart; registry sırası)                     │
│  ┌─────────────────────────────┐  ┌─────────────────────────────┐          │
│  │ ● Fiyatlar (yfinance)  green│  │ ● Temel (yfinance)    amber │          │
│  │ prices · GİRDİ              │  │ fundamentals · GİRDİ        │          │
│  │ Son güncelleme: 30.05.2026 │  │ Son güncelleme: 12.02.2026  │          │
│  │ Kapsam: %99 (261/263)      │  │ Kapsam: %82 (180/220)       │          │
│  │ Son koşu: 02.06 ✓ 263 satır│  │ Son koşu: 12.02 ✓           │          │
│  │ Besler: 8 momentum faktörü │  │ Besler: Piotroski, KDM      │          │
│  │ ✓ varlık ✓ tazelik ✓ şema  │  │ ✓ varlık ⚠ kapsam ✓ PIT     │          │
│  │ ✓ PIT  ✓ faktör-kapsam     │  │ ⚠ kapsam tabanın altında    │          │
│  │ [Detay ▾]                   │  │ [Detay ▾]                   │          │
│  └─────────────────────────────┘  └─────────────────────────────┘          │
│  ... (her kaynak için bir kart)                                            │
├──────────────────────────────────────────────────────────────────────────┤
│  Kart [Detay ▾] açılınca: check tablosu                                     │
│  ┌────────────────────────────────────────────────────────────────────┐   │
│  │ Kontrol          Durum    Açıklama                          Ölçüm    │   │
│  │ Varlık           ● yeşil  700 belge                          —       │   │
│  │ Kapsam           ⚠ sarı   180/220 sembol (%82)              0.82     │   │
│  │ Tazelik          ● yeşil  En güncel 12.02 (eşik 120g)       110g     │   │
│  │ Şema/aralık      ● yeşil  0 aralık-dışı                      0       │   │
│  │ PIT damgası      ● yeşil  available_at dolu                  0 null  │   │
│  │ PIT tutarlılık   ● yeşil  period_end ≤ available_at ≤ bugün  ok      │   │
│  │ Çapraz doğrulama ⚠ sarı   İşY vs yf net_income medyan |Δ|%18 0.18    │   │
│  └────────────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────────┘
```

Kart yapısı `Card`/`CardHeader`, durumlar `Spinner`/`ErrorState` (mevcut
`States.tsx`), faktör adları `algoLabel` (features.ts), tarihler `trDate`,
oranlar `pct`. Hiç yeni renk paleti uydurulmaz — mevcut emerald/amber/rose/slate.

---

## 8. API CEVAP ŞEKLİ (örnek JSON)

`GET /api/health/data`:

```json
{
  "generated_at": "2026-06-02T14:30:00Z",
  "overall": "amber",
  "counts": { "green": 8, "amber": 2, "red": 1, "skipped": 0, "unknown": 0 },
  "scoring_universe_n": 259,
  "sources": [
    {
      "source_id": "prices",
      "name_tr": "Fiyatlar (yfinance)",
      "role": "input",
      "status": "green",
      "collections": ["prices"],
      "feeds": ["momentum_12_1","trend_leaders","fifty_two_week","sector_rotation_short",
                "momentum_acceleration","mean_reversion_rsi","short_momentum_3_1",
                "relative_breakout_vs_index","vol_filter"],
      "ingest_cmd": "uv run python -m app.cli ingest-prices",
      "last_updated": "2026-05-30",
      "coverage_pct": 0.992,
      "expected_n": 263,
      "present_n": 261,
      "pit_field": null,
      "last_job": {
        "job": "ingest-prices", "started_at": "2026-06-02T06:00:00Z",
        "finished_at": "2026-06-02T06:04:11Z", "status": "success",
        "rows": 263, "error": null
      },
      "findings": [
        { "check_id": "existence", "status": "green", "summary_tr": "343.360 belge", "metric": 343360, "detail": null },
        { "check_id": "coverage", "status": "green", "summary_tr": "261/263 sembol kapsanıyor", "metric": 0.992,
          "detail": { "expected": 263, "present": 261, "missing": ["XYZ","ABC"] } },
        { "check_id": "freshness", "status": "green", "summary_tr": "En güncel 30.05.2026 (eşik 4g)", "metric": 3,
          "detail": { "latest": "2026-05-30", "amber_after": 4, "red_after": 7 } },
        { "check_id": "schema_range", "status": "green", "summary_tr": "0 aralık-dışı bar", "metric": 0,
          "detail": { "checked": 343360, "violations": 0 } },
        { "check_id": "pit_present", "status": "skipped", "summary_tr": "PIT damgası yok (fiyat)", "metric": null, "detail": null },
        { "check_id": "missing_factor_rate", "status": "green",
          "summary_tr": "Scoring algoları faktör-kapsamı tabanda", "metric": 0.01, "detail": null }
      ]
    },
    {
      "source_id": "isy_financials",
      "name_tr": "İş Yatırım MaliTablo",
      "role": "input",
      "status": "amber",
      "collections": ["isyatirim_financials"],
      "feeds": ["piotroski_fscore","quality_value_momentum"],
      "ingest_cmd": "uv run python -m app.cli ingest-isyatirim",
      "last_updated": "2025-12-31",
      "coverage_pct": 0.86,
      "expected_n": 220,
      "present_n": 190,
      "pit_field": "available_at",
      "last_job": { "job": "ingest-isyatirim", "started_at": "2026-06-01T05:00:00Z",
                    "finished_at": "2026-06-01T05:22:00Z", "status": "success", "rows": 190, "error": null },
      "findings": [
        { "check_id": "existence", "status": "green", "summary_tr": "952 belge", "metric": 952, "detail": null },
        { "check_id": "coverage", "status": "amber", "summary_tr": "190/220 sembol (%86)", "metric": 0.86, "detail": {"expected":220,"present":190} },
        { "check_id": "freshness", "status": "green", "summary_tr": "En güncel 31.12.2025 (eşik 120g)", "metric": 90, "detail": null },
        { "check_id": "schema_range", "status": "green", "summary_tr": "0 aralık-dışı", "metric": 0, "detail": null },
        { "check_id": "pit_present", "status": "green", "summary_tr": "available_at dolu", "metric": 0, "detail": null },
        { "check_id": "pit_sanity", "status": "green", "summary_tr": "period_end ≤ available_at ≤ bugün", "metric": 0, "detail": null },
        { "check_id": "cross_validation", "status": "amber",
          "summary_tr": "İşY vs yfinance net_income medyan |Δ| %18", "metric": 0.18,
          "detail": { "total_assets": 0.07, "net_income": 0.18, "n_common": 142 } }
      ]
    }
  ],
  "manifest": [
    { "group_tr": "Piyasa", "sources": [
        { "name_tr": "Fiyatlar (yfinance)", "collection": "prices",
          "desc_tr": "günlük OHLCV; 259 hisse + XU100 + USDTRY + SYNTH_<sektör>",
          "feeds_tr": ["8 momentum/trend faktörü","regime","vol_filter"] } ] },
    { "group_tr": "Temel", "sources": [ /* fundamentals, isy_financials */ ] },
    { "group_tr": "BIST-özgü", "sources": [ /* foreign, capital_events, bank_ratios */ ] }
  ]
}
```

`GET /api/health/data/{source_id}` → tek `SourceHealth` objesi (yukarıdaki
`sources[]` elemanının aynısı).
`GET /api/health/manifest` → `{ "manifest": [...] }` (probe çalıştırmadan, hızlı).

---

## 9. Uygulama sırası (ileride, bu PR'da DEĞİL)

```
1. models/registry.py + models/report.py (saf)           → verify: import + mypy/ruff
2. checks.py (saf) + test_data_health.py (48 vaka)        → verify: uv run pytest (DB'siz)
3. repository.py (probe'lar, read-only)                   → verify: elle bir Mongo'ya karşı
4. service.py (agregasyon)                                → verify: build_health_report() smoke
5. api/health_routes.py + app.py include                  → verify: curl /api/health/data
6. frontend: types + api + DataHealthPage + NavBar + route → verify: npm run build (tsc -b)
7. job_runs entegrasyonu (kardeş görev hazır olunca)      → verify: last_job alanları dolu
8. docs/ARCHITECTURE.md modül satırı + CLAUDE.md kapsam   → verify: gözden geçir
```

**Doğrulama kriterleri (goal-driven):**
- `uv run pytest` — 48 yeni check testi DB'siz geçer (mevcut 20+ test bozulmaz).
- `GET /api/health/data` — tüm canlı koleksiyonlar için statü döner, hata yok.
- Bilinen-bayat bir koleksiyon (örn. eski `fundamentals`) AMBER/RED gösterir.
- `npm run build` (tsc -b dahil) temiz; sayfa light+dark'ta okunur, full-width.
- Determinizm: `/api/health/data` ardışık iki çağrıda aynı sıra/aynı statü
  (veri değişmediyse).

---

## 10. Açık varsayımlar (karpathy: belirsizlikleri açıkça yaz)

1. **`job_runs` şeması** `{job, started_at, finished_at, status, rows, error}`
   olarak verildi (kardeş görev). `status` değerleri `"success"|"error"|"running"`
   varsayıldı; farklıysa `check_job_run` eşlemesi 1 satırda güncellenir.
2. **`job` → kaynak eşlemesi** CLI komut adıyla yapılır (`ingest-prices`,
   `ingest-fundamentals`, `ingest-isyatirim`, `ingest-bank-ratios`,
   `compute-signals`, `backtest`, `calibrate`). `ingest-isyatirim` üç kaynağa
   (foreign/capital/isy_financials) map'lenir → üçü aynı son-koşuyu paylaşır.
3. **Eşik değerleri** ilk önerilerdir (registry'de tek yerde); gerçek bayatlık
   gözlemlendikçe ayarlanır. Hafta sonu için fiyat/sinyal eşiği 4 gün seçildi.
4. **Coverage paydaları** registry'den türetilir; `scoring_universe()` ve
   `sector_map` repository'den okunur (canlı, sabit değil) — universe değişince
   otomatik uyum.
5. **Performans:** `prices` (343k belge) aralık-check'i full-scan değil
   aggregation `$match`-count ile; tüm rapor tek HTTP çağrısında <~1-2 sn hedefi.
   Gerekirse `/data` cevabı kısa TTL'le cache'lenebilir (frontend zaten staleTime
   kullanıyor) — ama backend cache şimdilik kapsam dışı.
6. **Read-only garanti:** `data_health` hiçbir koleksiyona yazmaz; `core/db.py`
   `DOCUMENT_MODELS` değişmez (job_runs hariç, o da kardeş görevde). Modül mevcut
   sisteme sıfır-davranış-değişikliği ile eklenir.
```
