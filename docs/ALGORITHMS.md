# Algoritmalar

Sözleşme: `Algorithm.compute(ctx) -> AlgorithmResult(score, features, version)`.
`score` yalnızca sonlu `0–100` veya `None` olabilir. Pipeline sonlu olmayan bir
sonucu eksik sayar; `score=None ≠ 0` invariant'ı korunur.

## Üretim faktörleri (6)

Ham ağırlıkların toplamı 1.03'tür; `missing_as_zero` paydada bu toplamı kullanır.

| Algoritma | id | Ham ağırlık | Tanım |
|---|---|---:|---|
| Momentum 12−1 | `momentum_12_1` | 0.3305 | Tamamlanmış aylardan 12 ay momentum, son ay atlanır; ham getiri kesitsel rank edilir |
| Trend Liderleri | `trend_leaders` | 0.1226 | Ayarlanmış OHLC üzerinde EMA/ATR/ADX + ortak takvimde XU100 göreli güç |
| 52-Hafta Gücü | `fifty_two_week` | 0.2073 | Ayarlanmış 52-hafta zirvesine yakınlık, trend, hacim ve ortak-takvim RS |
| Sektör Rotasyonu | `sector_rotation_short` | 0.2646 | Hisse/sektör/XU100 aynı işlem günlerine inner-align edilerek 5 günlük fazla getiri |
| Göreli Kırılım | `relative_breakout_vs_index` | 0.0281 | Bugünkü hisse/XU100 oranı, bugünü içermeyen önceki 40 günün zirvesine karşı |
| Piyasa-residüel momentum proxy | `residual_momentum` | 0.0769 | ~36 ay günlük XU100 alpha/beta regresyonu; son 12−1 ay residual toplamı/oynaklığı; kesitsel rank |

`residual_momentum`, Blitz–Huij–Martens'in Fama–French üç-faktör formülünün
birebir kopyası değildir; projede PIT SMB/HML serileri bulunmadığından açıkça
XU100 tek-faktör proxy'si olarak adlandırılır.

## Combiner ve veto

```text
combined = Σ(score_i · w_i) / Σ(tüm üretim ağırlıkları)
```

Eksik faktör paydadan atılmaz. Eşikler `≥50 STRONG_BUY`, `≥40 BUY`, `≥30 HOLD`,
aksi `AVOID` olarak kalır. PANIC/BEAR/yüksek-vol tavanları 50'nin altındadır;
`missing_as_zero`, etiketler ve 49.99 veto invariant'ları değiştirilmemiştir.

## Veri ve sayısal güvenlik

- Çok-serili getiriler aynı takvim noktalarında hesaplanır; bağımsız son-N bar
  kıyası yapılmaz.
- yfinance ham OHLC'si ATR/ADX öncesinde `adj_close/close` katsayısıyla aynı
  baza getirilir.
- `NaN`/sonsuz skor combiner'a giremez. Sağlık motorunda eksik bileşen `None`
  olur ve mevcut bileşenlerin ağırlıklarıyla yeniden normalize edilir.
- Kesitsel üretim rank'larında determinizm için `(value, symbol)` tie-break'i
  korunur. Araştırma IC'sindeki Spearman ise istatistiksel tanıma uygun biçimde
  bağlı değerlere ortalama rank verir.

## Gözlem faktörleri

`momentum_acceleration`, `mean_reversion_rsi`, `short_momentum_3_1`,
`vol_filter`, `low_risk_momentum`, `piotroski_fscore`, `analyst_consensus`,
`quality_value_momentum`, `value_composite`, `gross_profitability`,
`low_volatility`, `foreign_flow`, `dilution_flag`, `bank_quality` ve
`health_score` açıklama/araştırma içindir; combined skora girmez.

Piotroski skoru yalnız dokuz kriterin tamamı mevcutsa üretilir ve `points/9`
olarak ölçeklenir. Eksik altı kriterli sonuç 100'e yeniden normalize edilmez.
`bank_quality` de CAR/NPL/ROE/ROA/NIM/maliyet-gelir setinin tamamı olmadan skor
üretmez. `quality_value_momentum` kalite, değer ve 120-gün momentum bacaklarının
üçünü de gerektirir. Sermaye olayı deposu “kontrol edildi/temiz” satırı tutmadığı
için `dilution_flag`, olay kaydı olmayan sembolü otomatik 100 saymaz; `None` döner.

## Kanıt sürümü

Formül denetiminden önce üretilen backtest/kalibrasyon kayıtları yeni motorla
karşılaştırılmaz. API yalnız `2026-07-10-formula-audit-v2` metodoloji sürümündeki
kayıtları güncel kanıt olarak sunar. Mevcut üretim ağırlıkları değiştirilmemiştir;
yeni formüller altında `calibrate` ve `weight-ab` yeniden çalıştırılmadan yeni
bir ağırlık benimsenemez. Bu ağırlıkların eski benimseme metrikleri tarihsel
kayıttır; güncel PIT kapıları açılana kadar ağırlıklar “yeniden doğrulanmış” sayılmaz.
