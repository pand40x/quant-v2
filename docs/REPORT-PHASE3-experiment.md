# Faz 3 Deneyi — 3 Gözlem Algosunun Skorlamaya Katkısı (8 vs 11 faktör)

**Tarih:** 2026-06-02 · **Soru:** Üç gözlem (observability) algosunu —
**Volatilite Filtresi (vol_filter)**, **Düşük Risk Momentum (low_risk_momentum)**,
**Kalite-Değer-Momentum (quality_value_momentum)** — üretimdeki **8 skorlama
faktörünün** yanına ekleyip ağırlık kalibrasyonu yaptığımızda, **out-of-sample**
(görülmemiş test) performans iyileşir mi? İyileşirse üretime alalım, iyileşmezse
kanıt-temelli ilkeyle hepsini gözlemde bırakalım.

**Kısa cevap: HAYIR. 11-faktörlü hiçbir varyant, 8-faktörlü üretim varsayılanını
OOS Sharpe'da yenmedi. Üretim aynen korundu; 3 algo gözlemde kaldı.**

---

## 1. Yöntem

### 1.1 Genelleştirilmiş kalibrasyon
`precompute_frames` mantığı genelleştirildi (`calibration.py`):
- **`precompute_frames_extended`**: her rebalance için 11 algo id'sinin
  (`EXTENDED_IDS` = 8 üretim + 3 aday) skorlarını yakalar.
- **Look-ahead güvenliği:** quality_value_momentum fundamentals ister; bu yüzden
  her rebalance tarihi `t` için **release-date-safe** fundamentals görünümü
  (`load_fundamentals_view(t)` → `Fundamentals.release_date <= t`) yüklenir ve
  `run_at(..., fundamentals_map=...)` ile geçirilir. Böylece qvm **point-in-time**
  geçmiş skor üretir. **Analist verisi BİLİNÇLİ olarak geçirilmedi** (snapshot-only
  → look-ahead olurdu).
- vol_filter ve low_risk_momentum **fiyat-only** (tam geçmiş), ek veri gerektirmez.

Optimizasyon fonksiyonları (`optimize`, `optimize_robust`, `_enforce_structure`,
`walk_forward`) faktör sayısını artık **frame skor matrisinden** (`scores.shape[1]`)
çıkarır; `default_w` / `core_n` / `algo_ids` parametreleri eklendi. **Mevcut 8-faktör
API'si bozulmadı** (varsayılanlar eski global'lere işaret eder; `calibrate` CLI ve
`run_calibration` aynen çalışır).

Birleştirici aynen `missing_as_zero`: `combined = Σ(skor_i·w_i) / Σ(tüm skorlama
ağırlıkları)`. Eksik (None) faktör paya 0 katkı verir ama ağırlığı paydada kalır.
Veto merdiveni (panic/bear/high-vol) runner.py ile birebir aynı.

### 1.2 Anti-overfit protokolü (Faz 2'den korundu)
- 44 aylık gözlem (2022-09-01 → 2026-04-01); faktörler ~14 ay lookback ister.
- **Train %60** (2022-09 → 2024-10), **Test %40** (2024-11 → 2026-04, görülmemiş).
- Tohum (seed) sabit → **deterministik**.
- **Adopsiyon kuralı:** Bir kalibre varyant, üretim 8-faktör varsayılanını TEST
  Sharpe'da **≥ 0.10 marjla** yenmedikçe ÜRETİME ALINMAZ.

### 1.3 Karşılaştırılan dört şey (TEST / OOS)
- **(a) default_8f** — üretim 8-faktör varsayılanı (fiyat-only 8-faktör frame'ler).
- **(b) ext_seed** — 11-faktör; 3 aday küçük tohum ağırlıkla (her biri 0.03)
  eklenip yeniden normalize edildi.
- **(c) ext_free** — 11-faktör serbest optimizasyon (tek ağırlık ≤ %35, Sharpe maks).
- **(d) ext_robust** — 11-faktör kısıtlı (çekirdek ≥ %55, tek ≤ %30, bloklar-arası
  ortalama Sharpe hedefi).

---

## 2. Sonuçlar

### 2.1 Karşılaştırma tablosu — TRAIN vs TEST

| Aday | TRAIN CAGR / Sharpe | TEST (OOS) CAGR / Sharpe |
|---|---:|---:|
| **(a) Varsayılan 8-faktör** | 52,9% / 1,05 | **86,4% / 2,49** ✓ en iyi OOS |
| (b) 11-faktör tohum (ext_seed) | 65,9% / 1,24 | 70,9% / 2,32 |
| (c) 11-faktör serbest (ext_free) | 245,2% / 3,12 | 54,8% / 1,70 |
| (d) 11-faktör robust (ext_robust) | 244,3% / 2,52 | 68,0% / 2,02 |

OOS Sharpe sıralaması: **8-faktör (2,49) > ext_seed (2,32) > ext_robust (2,02) >
ext_free (1,70)**. Üç 11-faktörlü varyantın **hepsi** OOS'ta varsayılandan daha
kötü. En yakın olan ext_seed bile **-0,17** geride (marj +0,10 sağlanmıyor, üstelik
işaret negatif).

### 2.2 Walk-forward (3 fold, görülmemiş test)
8-faktör varsayılan vs 11-faktör kalibre (fold içinde train üzerinde optimize):

| Fold | Test dönemi | Varsayılan 8f Sharpe | Kalibre 11f Sharpe |
|---|---|---:|---:|
| 1 | 2023-08 → 2024-06 | 1,82 | 1,75 |
| 2 | 2024-07 → 2025-05 | -0,44 | 0,79 |
| 3 | 2025-06 → 2026-04 | 2,52 | 1,86 |

Karışık ve tutarsız: 11-faktör yalnızca fold-2'de (zayıf piyasada) öne geçti,
fold-1 ve fold-3'te geride kaldı. Üstelik fold ağırlıkları aşırı oynak
(vol_filter ağırlığı fold-1'de 0,62, fold-3'te 0,26; qvm fold-2'de 0,16,
fold-3'te 0,001) — istikrarlı bir sinyal yok, pencere gürültüsü kovalanıyor.

### 2.3 Neden katkı yok / negatif?
- **ext_free overfit eder:** TRAIN Sharpe 3,12 → OOS 1,70 çöküşü. Optimizer
  vol_filter'a (0,35) ve qvm'ye (0,25) yüklenip eğitim penceresindeki gürültüyü
  sömürüyor; çekirdek momentum sıfıra iniyor (trend_leaders 0,0015) → genelleme yok.
- **ext_seed bile zarar verir:** 3 algoyu küçük ağırlıkla eklemek, `missing_as_zero`
  paydasını büyütüp çok-faktör onaylı isimlerin combined skorunu seyreltiyor;
  özellikle qvm erken dönemde neredeyse boş (aşağıdaki kapsama uyarısı) → paya 0,
  paydaya ağırlık → net olumsuz.
- **İstatistiksel güç düşük:** 44 aylık gözlemle 11 ağırlık kalibre etmek 8'den
  bile daha zayıf; literatür prior'ı (üretim varsayılanı) baskın kalmalı.

---

## 3. Karar

> **11-faktör konfigürasyonu ÜRETİME ALINMADI.** En iyi 11-faktör varyantı
> (ext_seed, OOS Sharpe 2,32) 8-faktör varsayılanı (2,49) marjla yenemedi
> (kural: ≥ +0,10). `builtin.py` **DEĞİŞTİRİLMEDİ**: vol_filter, low_risk_momentum
> ve quality_value_momentum **gözlemde (observability) kalır**, combined_score'a
> girmez.

Bu, kanıt-temelli ilkenin birebir uygulamasıdır: "gözlem algosu var, ekleyelim"
demiyoruz; OOS'ta ölçülebilir, marjlı bir iyileşme yoksa üretim değişmez.

**Standart backtest (üretim, değişmemiş konfig) teyidi:**
`uv run python -m app.cli backtest` →
2023-05 → 2026-05 (2,94y), 36 rebalans, **strateji CAGR %67,3 / Sharpe 1,73**
(XU100 CAGR %47,5 / Sharpe 1,55; alpha ~%27,7 yıllık). Ağırlıklar değişmediği için
bu sayılar Faz 2 ile tutarlı.

---

## 4. Look-ahead / kapsama uyarıları

- **Release-date-safe fundamentals:** qvm skorları her rebalance'ta yalnızca
  `release_date <= t` olan mali tablolardan üretildi → look-ahead yok.
- **Erken dönem qvm seyrek:** Fundamentals release tarihleri ağırlıkla 2024+
  (yıla göre yayınlanan satır: 2021:1, 2022:9, 2023:26, **2024:233, 2025:224,
  2026:207**). Yayınlanmış fundamentals'a sahip ayrık sembol sayısı:
  2022-09 → ~10, 2023-06 → ~24, **2024-06 → 234**. Yani train penceresinin ilk
  ~1,5 yılında qvm sembollerin neredeyse hiçbiri için skor üretemiyor (None → 0).
  Bu, qvm'nin geçmişte zayıf görünmesinin yapısal nedeni; daha uzun/erken
  fundamentals geçmişi gelmeden qvm'yi skorlamaya almak veri-temelli değil.
- **Analist verisi kullanılmadı:** snapshot-only (point-in-time geçmişi yok) →
  backtest'e sokmak look-ahead olurdu; bilinçli dışarıda.
- **Banka/sigorta** qvm'de zaten hariç (EXCLUDED), Faz 2 ile tutarlı.

---

## 5. Değişen dosyalar
- `backend/app/modules/backtest/calibration.py` — `EXTENDED_IDS`,
  `EXTENDED_DEFAULT_W`, `precompute_frames_extended`, `_precompute` (ortak yapıcı),
  `optimize/optimize_robust/_enforce_structure/walk_forward/weights_dict`
  parametreleştirildi, `run_calibration_extended`. **8-faktör yolu bozulmadı.**
- `backend/app/modules/backtest/models.py` — `CalibrationRun.experiment` alanı
  (`"8factor"` / `"11factor"`) ayırt edici.
- `backend/app/cli.py` — `calibrate-extended` komutu.
- `backend/tests/test_calibration_extended.py` — 6 DB-free test (id/tohum şekli,
  k-çıkarımı, normalizasyon, çekirdek tabanı, determinizm, 8-faktör API dokunulmaz).

Kalite: **26/26 pytest geçer** (20 eski + 6 yeni), **ruff temiz**, deterministik
(sabit seed). Deney sonucu `calibration_runs` koleksiyonuna `experiment="11factor"`
ile yazıldı.

---

## 6. Tekrar üretim
```bash
# 11-faktör deneyi (8 vs 11, train/test + walk-forward, sonucu DB'ye yazar)
uv run python -m app.cli calibrate-extended

# Üretim (8-faktör) kalibrasyonu — karşılaştırma için
uv run python -m app.cli calibrate

# Standart backtest (üretim konfig, değişmedi)
uv run python -m app.cli backtest

# Testler + lint
uv run pytest -q
uv run ruff check app/ tests/
```
