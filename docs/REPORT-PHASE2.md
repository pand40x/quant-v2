# Faz 2 Raporu — Kalibrasyon, Validasyon & Gözlem Algoları

**Tarih:** 2026-06-02 · **Odak:** algoritma ağırlık optimizasyonu/kalibrasyonu
(ana), gözlem algoları (ikincil). Banka & sigorta bilinçli olarak **devre dışı**.

---

## 1. Ağırlık Kalibrasyonu — yöntem

**Kilit mühendislik:** Per-sembol *ham* algo skorları ağırlıktan bağımsızdır;
sadece birleştirme ağırlığa bağlıdır. Bu yüzden her rebalance için skor matrisi +
veto girdileri + gerçekleşen ileri getiri **bir kez** hesaplanır (`calibration.py`
→ `precompute_frames`), sonra binlerce aday ağırlık **milisaniyede** değerlendirilir
(combine → veto → label → sektör-bilinçli top-8 → portföy getirisi). Saatlerce
sürecek backtest taraması saniyelere iner (~780 değerlendirme/sn).

**Look-ahead-safe train/test:** 44 aylık gözlem (2022-09 → 2026-04, faktörler ~14 ay
lookback ister). Train %60 (2022-09→2024-10), Test %40 (2024-11→2026-04, görülmemiş).
Üç optimizasyon stratejisi denendi, hepsi TRAIN'de optimize → TEST'te doğrulandı:
- **Serbest:** kısıtsız, tek ağırlık ≤ %35, Sharpe maksimize.
- **Kısıtlı + tutarlılık:** çekirdek ≥ %55, tek ağırlık ≤ %30, hedef = bloklar-arası
  ortalama Sharpe (rejim-robustluğu).
- **Kısıtlı + prior'a çekme:** robust'un literatür prior'ı ile %50 harmanı.

## 2. Sonuç — varsayılan ağırlıklar validasyondan robust çıktı

| Aday | TRAIN CAGR / Sharpe | TEST (OOS) CAGR / Sharpe |
|---|---:|---:|
| **Varsayılan (literatür)** | 52,9% / 1,05 | **86,4% / 2,49** ✓ |
| Serbest optimizasyon | 156,9% / 2,80 | 31,0% / 1,00 |
| Kısıtlı + tutarlılık | 127,1% / 2,46 | 49,1% / 1,33 |
| Kısıtlı + prior'a çekme | 78,0% / 1,62 | 56,5% / 1,71 |

**Walk-forward (3 fold, görülmemiş test):** kalibre Sharpe sırasıyla
2,94 / **-0,38** / 1,48 (default 1,82 / 0,04 / 2,54) — tutarsız.

**Karar: varsayılan ağırlıklar korundu (değiştirilmedi).** Hiçbir kalibre varyant
out-of-sample'da default'u marjla yenemedi. Bu, **kanıt-temelli ilkenin** birebir
uygulaması: ağırlık "train'de iyi görünüyor" diye değişmez.

### Neden?
- **Serbest optimizasyon overfit eder:** TRAIN'de muhteşem (Sharpe 2,80), TEST'te
  zayıf (1,00). Optimizer eğitim penceresindeki gürültüyü, küçük "rally-catch"
  faktörlerine (mean_rev, mom_acc) yığarak sömürüyor.
- **İstatistiksel güç düşük:** 44 aylık gözlemle 8 ağırlık kalibre etmek zayıftır;
  literatür prior'ı baskın kalmalı.
- Çıktı `calibration_runs` koleksiyonuna yazılır, `/api/calibration/latest` ile
  sunulur, frontend **Validasyon** sayfasında görselleşir.

### İleride anlamlı kalibrasyon için
Daha uzun geçmiş · banka/sigorta verisi (sonraki oturum) · daha sık rebalans →
gözlem sayısını artırarak prior'dan sapmaya istatistiksel zemin sağlar.

---

## 3. Gözlem Algoları (banka/sigorta hariç) + veri

yfinance'in BIST fundamentals + analist kapsaması ampirik doğrulandı (income/
balance/cashflow ~%100, hedef fiyat + öneri çoğu büyük/orta cap'te). İngest edildi:
**234 sembol fundamentals + 68 analist** (`fundamentals`, `analyst_data`
koleksiyonları; banka/sigorta atlandı).

Dört gözlem algoritması eklendi (combined_score'a **girmez**, sadece DIAGNOSTİK UI):

| Algo | Kapsama | Ne ölçer |
|---|---|---|
| **Düşük Risk Momentum** | 260 | Volatiliteye göre düzeltilmiş momentum + R² + sığ düşüş (fiyat-only) |
| **Piotroski F-Skor** | 232 | 9-kriterli bilanço kalitesi (banka/sigorta hariç) |
| **Kalite-Değer-Momentum** | 233 | ROA + kazanç getirisi + momentum kompoziti |
| **Analist Konsensüsü** | 68 | Hedef fiyat yukarı potansiyeli × öneri eğilimi |

Hisse detayındaki DIAGNOSTİK bölümü artık 1 yerine **5 algoritma** + değere-duyarlı
yorumlarla zenginleşti. Banka/Sigorta Kalitesi **kasıtlı yok** (point-in-time
verileri sonraki oturumlarda sağlanacak).

---

## 4. Doğrulama & test
- 20/20 unit test geçer (6 yeni: gözlem None-gating + banka exclusion).
- ruff temiz. Backtest ağırlıkları değişmedi; güncel standart koşu CAGR %67.3 / Sharpe 1.73
  (ilk %84 ölçümü Koza ticker-fix öncesiydi; bkz. docs/REPORT.md güncelleme notu).
- Yeni CLI: `calibrate`, `ingest-fundamentals`.

## 5. Tekrar üretim
```bash
uv run python -m app.cli ingest-fundamentals   # fundamentals + analist (bir kez)
uv run python -m app.cli compute-signals        # DIAGNOSTİK dolar
uv run python -m app.cli calibrate              # train/test + walk-forward
```
