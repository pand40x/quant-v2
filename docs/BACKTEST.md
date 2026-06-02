# Backtest Metodolojisi — Standartlaştırılmış

**Tek, sabit timerange: 3 yıl.** Tüm backtest'ler aynı parametrelerle koşar ki
sonuçlar karşılaştırılabilir olsun. Parametreler `core/config.py`'de sabittir.

## Standart parametreler
| Parametre | Değer |
|---|---|
| Pencere | son **3 yıl** (en güncel veri tarihinden geriye) |
| Rebalance | aylık (her ayın ilk işlem günü) |
| Pozisyon | **top-8**, sektör-bilinçli (sektör başına soft cap 2), eşit ağırlık |
| Maliyet | komisyon 0 (hisse), **slippage 10 bps/yön** (round-trip 20 bps/isim) |
| Benchmark | XU100 al-tut, aynı pencere |
| Boş ay | alınabilir isim yoksa → nakit (getiri 0) |

## Look-ahead güvenliği (kutsal)
Her rebalance tarihi `t`'de sinyaller **yalnızca ts ≤ t** barlarıyla hesaplanır
(`build_contexts` her çerçeveyi `df[df.index <= at]` ile dilimler). Gerçekleşen
getiri `t → t_next` ölçülür. Sentetik sektör endeksleri geçmiş getirilerin
cumprod'u olduğundan `t`'deki seviye geleceğe bağlı değildir → sızıntı yok.

## Determinizm
Pick'ler engine'in `(-combined_score, symbol)` sıralamasından gelir; momentum
cross-sectional rank `(value, symbol)` ile tie-break'lenir. Aynı girdi → aynı çıktı.

## Metrikler
`total_return, cagr, vol_annual, sharpe (rf=0), max_drawdown, win_rate (aylık),
beta, alpha_annual (Jensen), excess_cagr (vs BIST100)`. Strateji ve benchmark için
ayrı hesaplanır, `backtest_runs` koleksiyonuna yazılır.

## Ağırlık Kalibrasyonu (Faz 2) — `calibration.py`

**Hızlı değerlendirme:** Ham algo skorları ağırlıktan bağımsız olduğundan, her
rebalance için skor matrisi + veto girdileri + ileri getiri bir kez precompute edilir;
sonra binlerce aday ağırlık milisaniyede değerlendirilir (~780/sn).

**Anti-overfit protokol:** look-ahead-safe train/test bölmesi (%60/%40) + 3-fold
walk-forward. Adaylar TRAIN'de optimize, TEST'te (görülmemiş) doğrulanır. **Default
ancak out-of-sample açık marjla (≥0.10 Sharpe) yenilirse değiştirilir.**

**Bulgu:** serbest optimizasyon overfit eder (TRAIN Sharpe 2.80 → TEST 1.00);
varsayılan literatür ağırlıkları OOS'ta en robust (TEST Sharpe 2.49). ~44 aylık
gözlem 8 ağırlık için istatistiksel olarak zayıf. **Karar: ağırlıklar değiştirilmedi.**
Sonuç `calibration_runs`'a yazılır, Backtest sayfasındaki "Bu sonuçlara neden
güvenebilirim?" bölümünde (sade özet + katlanır teknik detay) görselleşir.

## Çalıştırma
```bash
uv run python -m app.cli backtest      # son 3 yıl, BIST evreni
uv run python -m app.cli calibrate     # train/test + walk-forward kalibrasyon
```
Sonuç MongoDB `backtest_runs`'a yazılır, `/api/backtest/latest` ile sunulur,
frontend "Backtest Raporu" sayfasında görselleşir.

## Önemli uyarılar
- Getiriler **TRY nominal**. 2023-2026 Türkiye yüksek-enflasyon dönemi; reel
  getiriler nominalin epey altında. BIST100'ün kendisi de aynı dönemde yüksek
  nominal getiri üretti — bu yüzden mutlak sayılar değil, **BIST'e göre alpha**
  ve **Sharpe** anlamlıdır.
- Ağırlık/eşikler başlangıç hipotezi. Bu motor onları doğrulamak için var;
  "garanti performans" gibi sunulamaz.
- `bank_quality_veto` kapalı (point-in-time banka oranı yok) — banka pickleri
  bu yüzden vetolanmadan geçer; Faz 2'de point-in-time oranla açılabilir.
