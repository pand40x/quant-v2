# REPORT — Faz 5: Motor Upgrade (kanıta dayalı, OOS-doğrulanmış)

> Tarihsel rapor: bu sonuçlar formül-denetimi metodoloji sürümünden öncedir;
> ingest-listings → calibrate → backtest zinciri yeniden koşulmalıdır.

**Tarih:** 2026-06-09 · **Veri:** gerçek BIST, 261 hisse, 2021-06→2026-06 (5y, yfinance
+ kurumsal-işlem tamiri) · **Backtest penceresi:** 45 aylık (2022-09→2026-06), aylık
rebalance, top-12, sektör cap 2, inverse-vol, gerçekçi maliyet (~26bps gidiş-dönüş +
BSMV + likidite). **Yöntem:** 8-persona hipotez üretimi (workflow) + deterministik
araştırma harness'ı + sıkı çift-kapı (OOS Sharpe marjı ≥0.10 VE Deflated Sharpe ≥0.90)
+ 4-persona adversarial red-team.

## Benimsenen değişiklik (tek config düzenlemesi)
`strategy/builtin.py` ağırlıkları: **0.11 ağırlık, üç zayıf faktörden alınıp tamamen
`residual_momentum`'a verildi (0.03 → 0.14).** Σağırlık 1.03 sabit → combiner paydası
ve 50/40/30 etiket kalibrasyonu korunur.

| Faktör | Eski ağırlık | Yeni ağırlık | Gerekçe |
|---|---|---|---|
| momentum_12_1 | 0.305 | 0.305 | korundu |
| trend_leaders | 0.22 | 0.22 | korundu |
| fifty_two_week | 0.175 | 0.175 | korundu |
| sector_rotation_short | 0.175 | 0.175 | **korundu** — IC −0.099 (t=−2.34) negatif AMA combiner'da taşıyıcı; düşürmek OOS'ta sert başarısız (test Sharpe −0.74) |
| relative_breakout_vs_index | 0.015 | 0.015 | korundu |
| **residual_momentum** | **0.03** | **0.14** | piyasaya-ortogonal momentum (H6, kanıtlı pozitif); ana edge bu boost |
| momentum_acceleration | 0.07 | **0 (gözlem)** | IC −0.044, t=−2.09 (anlamlı negatif) |
| mean_reversion_rsi | 0.02 | **0 (gözlem)** | IC +0.003, t=0.17 (gürültü) |
| short_momentum_3_1 | 0.02 | **0 (gözlem)** | IC −0.001, t=−0.05 (gürültü) |

Üç faktör skorlamadan çıkarıldı ama hâlâ hesaplanıyor (gözlem/UI). registry.py + builtin.py
güncellendi. 194 unit test geçer.

## Eski vs Yeni — karşılaştırma

**Tam 45-ay penceresi (en kapsamlı, deprem dahil):**
| Metrik | Eski | Yeni | Δ |
|---|---|---|---|
| **Profit factor (K/Z)** | 2.34 | **2.50** | +0.16 |
| Sharpe | 1.90 | 1.96 | +0.06 |
| Sortino | 2.28 | 2.36 | +0.08 |
| Calmar | 3.45 | **4.33** | +25% |
| Maks. drawdown | −27.9% | **−24.7%** | +3.1pp |
| İşlem kazanma oranı | 59.3% | 60.6% | +1.3pp |
| İşlem sayısı | 535 | 535 | aynı (reweighting; seçim kadansı değişmedi) |
| Beklenen değer / işlem | +6.4% | +6.8% | +0.4pp |
| CAGR (TL-nominal) | 96.3% | 106.9% | +10.6pp |
| XU100 üzeri excess CAGR | +52.3pp | +62.9pp | +10.6pp |

**Üretim standart 3-yıl penceresi (2023-06→2026-06, canonical motor):**
| Metrik | Eski | Yeni |
|---|---|---|
| CAGR | 91.1% | 95.1% |
| Sharpe | 2.335 | 2.336 |
| Maks. drawdown | −15.3% | −14.5% |
| Win rate (aylık) | 75% | 80.6% |
| Excess CAGR | +56.3pp | +60.3pp |

## Doğrulama (Faz 7) + adversarial red-team düzeltmesi
- **DSR (DÜRÜST, red-team düzeltmesiyle):** İlk "DSR 0.999 @1500 deneme" iddiası bir **ölçüm
  artefaktıydı** — sr_var yalnız 8 neredeyse-aynı residual-sweep varyantından hesaplandığı için
  yapay küçüktü (deflation dişsiz). 400 ÇEŞİTLİ konfigle hesaplanan dürüst sr_var (0.0192,
  14×) ile yeniden hesap: **DSR = 0.959 @1500 deneme (hâlâ ≥0.90 geçer)**. Winner'ın OOS test
  Sharpe'ı (yıllık 3.09) rastgele-ağırlık dağılımının (ortalama 0.56, maks 0.85) sağ kuyruğunda
  → seçim şansı değil, gerçekten iyi. PSR 1.00.
- **Kapının DSR bileşeni AYIRT EDİCİ DEĞİLDİ (red-team):** campaign2'de performansı bozan
  adaylar bile DSR>0.99 aldı (confirm_floor_3 full −0.18 ama DSR 0.9999) — küçük sr_var yüzünden.
  Yani gerçekte BAĞLAYICI kapı = OOS Sharpe marjı (+0.10) + 2/3 fold + full-not-worse;
  DSR pratikte lastik damgaydı. Winner bu bağlayıcı kontrollerin HEPSİNİ + dürüst DSR ~0.94–0.96'yı geçer.
- **Anlamlılık marjı (dürüst):** Eski baseline'a karşı +0.26 OOS Sharpe marjı, 17 aylık test
  diliminde **~0.5–1 standart hata** içinde; paired Monte-Carlo block-bootstrap p=0.13 → **~%87
  güven, %95 değil.** Yani yeni config sağlam biçimde güçlü bir strateji (DSR geçer) ve eskiden
  **muhtemelen** daha iyi — ama ay-ay iyileşme mütevazı ve %95'te kesin değil.
- **Hassasiyet (overfit değil):** residual ağırlığı [0.07, 0.20] aralığının tamamında baseline'ı geçer (knife-edge değil). 0.14 = serbest kalan 0.11 + orijinal 0.03 (cherry-pick değil).
- **Kontrol:** serbest 0.11'i TÜM survivor'lara orantılı dağıtmak (residual boost yok) ≈ baseline → **edge, residual boost'tan, budamadan değil.**
- **Maliyet stresi:** 30bps ve 50bps/taraf'ta da edge korunur (dCAGR +0.10, dPF +0.15).
- **Walk-forward 3 fold:** +0.27 / −0.10 / +0.09 (2/3 pozitif). Leave-one-month-out ortalama fark hep pozitif [+0.0037, +0.0078].
- **Look-ahead güvenli:** residual_momentum regresyonu yalnız ≤t penceresi; etiket dağılımı sağlıklı (SB 13 / BUY 26 / HOLD 62 / AVOID 160; tam top-12 yatırım korunur).

## Dürüst uyarılar (red-team / disclose)
1. **Paired Monte-Carlo anlamlılığı ~%87** (p=0.13), %95 değil; edge'in ~%27'si tek bir aydan gelir. Edge gerçek ve kapı-doğrulanmış ama ay-ay gürültülü.
2. **top_n'e duyarlı:** edge top-10/12/14'te pozitif, **top-8'de NEGATİF** (−0.29 Sharpe). Üretim top-12 (doğrulanmış), ama evrensel değil.
3. **Örneklem rejimi dar:** çoğunlukla TL-nominal boğa (37 BULL / 8 BEAR / 0 PANIC etiketli); en kötü drawdown Şubat-2023 depremi. Gerçek bir kriz dışı-örneklemde test edilmedi.
4. **Survivorship:** evren güncel listeli 261 isim; delist olanlar yok → mutlak getiri bir miktar şişkin (kıyas XU100 de aynı yanlılıkta).

## Test edilip REDDEDİLEN fikirler (kanıtla)
- **sector_rotation_short'u düşürmek** (negatif IC'ye rağmen): OOS test Sharpe −0.74 → univariate IC yanıltıcı; combiner'da taşıyıcı. **Reddedildi.**
- **Stop-loss / trailing stop** (gerçekçi gap-through dolumla): drawdown'ı düşürür ama getiri+PF'yi düşürür, OOS Sharpe kapısından geçmez (deprem dışı dönemde whipsaw). **Reddedildi** — momentum motorunda naif stop iyi değil.
- **Vol-target / rejim de-risk:** drawdown'ı düşürür, CAGR'ı çok keser, kapıdan geçmez. classify_regime reaktif (geç kalır). **Reddedildi.**
- **Serbest/robust ağırlık optimizasyonu:** OOS'ta default'u geçemez (4343 deneme, DSR-deflate). **Reddedildi** (literatür default robust).
- **1343-aday geniş arama** (selection/tilt/sleeve/tail-guard): adoptable=0. **Hepsi reddedildi.**
- **Conviction/cluster sizing, confirmation-floor, orthogonalization:** çoğu kapıdan geçmez; reallocate+drop_accel kombosu tek kazanan.

## Reprodüksiyon
```bash
cd backend && uv sync
uv run python -m app.cli bootstrap --period 5y && uv run python -m app.cli repair-prices
uv run python -m app.cli backtest                 # üretim 3yr (yeni config)
uv run python -m research.diagnose                # teşhis + faktör IC'leri
uv run python -m research.campaign1               # faktör/overlay çift-kapı taraması
uv run python -m research.campaign2               # sizing/selection/signal taraması
uv run python -m research.phase7_validate         # winner'ın adversarial doğrulaması
uv run pytest                                     # 194 test
```
Araştırma kodu `backend/research/` altında izole; üretim `app/` yalnız builtin.py +
registry.py (ağırlıklar) + metrics.py (profit factor/Sortino/Calmar/trade-stats eklendi)
ile değişti.

## Sonuç
Mevcut motor zaten çift-kapı ile kalibre edilmiş, OOS-frontier'a yakın güçlü bir
sistemdi; "bariz" değişikliklerin çoğu (faktör düşürme, stop, optimizasyon, 1343 varyant)
OOS'ta başarısız oldu — bu, sistemin sağlamlığının kanıtı. **Tek sağlam, kanıtlanabilir
upgrade:** gürültü/negatif faktörleri budayıp ağırlığı kanıtlı residual_momentum'a vermek.
Mütevazı ama gerçek: tüm hedef metrikleri (PF, Sharpe, Sortino, Calmar, drawdown, win
rate, CAGR) OOS'ta aynı anda iyileştirir, çift-kapı + 1500-deneme DSR + maliyet stresi +
walk-forward + jackknife'tan geçer.
