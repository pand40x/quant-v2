# Algoritmalar

Sözleşme: `Algorithm.compute(ctx) -> AlgorithmResult(score, features, version)`.
`score` 0-100 **veya None**. Stateless. **`score=None ≠ 0`** — pattern yok / kapı
geçilemedi demektir, "kötü hisse" değil. Features None'da bile dolar (açıklanabilirlik).

## Skorlayan faktörler (9) — `combined_score`'u besler

| Algoritma | id | Ağırlık | Temel fikir | Kapı (gate) |
|---|---|---|---|---|
| Momentum 12-1 | `momentum_12_1` | 30.5% | 12 ay getiri, son ay atla (Jegadeesh-Titman). Pipeline'da **cross-sectional yüzdelik rank** ile değişir | ≥14 ay-sonu |
| Trend Liderleri | `trend_leaders` | 22% | EMA50/200 yapısı + endekse göreli güç + ADX | close>EMA50/200, EMA50 eğim>0.005, RS60>1.03, ret20>0, ADV20≥50M |
| 52-Hafta Gücü | `fifty_two_week` | 17.5% | Zirveye yapışma + hacim onayı (George-Hwang) | proximity≥90, EMA20 eğim>0, rvol5>1.2, close>EMA50 |
| Sektör Rotasyonu | `sector_rotation_short` | 17.5% | 5g para-akışı: sektör endeksi yener + hisse sektörü yener | sector_excess>0 ve stock_excess>0 (saturating [25,75]) |
| Momentum Hızlanma | `momentum_acceleration` | 7% | ret20/20 − ret90/90 (uyanan hisse) | ret20>0 |
| Mean Reversion RSI | `mean_reversion_rsi` | 2% | 100−RSI, z-skor düzeltmeli (aşırı satım sıçraması) | ≥141 bar |
| Kısa Momentum 3-1 | `short_momentum_3_1` | 2% | 3 ay getiri, son ay atla | ≥5 ay-sonu |
| Göreli Kırılım | `relative_breakout_vs_index` | 1.5% | hisse/XU100 oranı yeni 40g göreli zirve | proximity≥0.97, ret40>0 |
| Residüel Momentum | `residual_momentum` | ~%3 | Piyasaya (XU100) arındırılmış 12-1 momentum, kesitsel rank (Blitz-Huij-Martens). **Faz 4/H6 — OOS+DSR ile gözlemden terfi** | ≥273 bar + endeks |

Çekirdek ~%87, rally-catch sleeve ~%13. Ağırlıklar **başlangıç hipotezi** —
backtest ile doğrulanır.

## Combiner — `missing_as_zero` (sistemin kalbi)

```
combined = Σ(score_i · w_i) / Σ(w_i)   # payda HEP tüm scoring ağırlıkları
```
Eksik (None) faktör paydadan **atılmaz**, 0 pay katar. Sonuç: 1-2 faktörlü hisseler
tepeye şişemez; çok-faktör-onaylı yüksek-güven pickleri öne çıkar. Bu yüzden canlı
en yüksek skor ~72'dir, 100 değil.

## Veto kademesi (combined'ı aşağı çeker)
| Veto | Koşul | Tavan |
|---|---|---|
| `panic_regime` | rejim PANIC | 40 |
| `high_volatility` | atr_pct > 6% | 49.99 |
| `bear_regime` | rejim BEAR | 49.99 |

**49.99 < 50** kritik: vetolanan pick STRONG_BUY'dan (≥50) BUY'a düşer, pozisyon
boyutu %6→%4 azalır. `bank_quality_veto` look-ahead için **kapalı** (sadece güncel
banka oranı var; point-in-time tarihçe Faz 2).

## Etiket eşikleri
`≥50 STRONG_BUY · ≥40 BUY · ≥30 HOLD · <30 AVOID` — `missing_as_zero` aralığına
kalibre. Combiner değişirse yeniden kalibre edilmeli.

## Bağlam — Regime Filter
XU100 ≥200 bar gerekir. **PANIC**: XU100 60g ATR/close>0.04 VEYA USDTRY 20g vol>0.025.
**BULL**: close>200g MA. **BEAR**: aksi. **UNKNOWN**: <200 bar.

## Gözlem (observability) — `combined_score`'a GİRMEZ, DIAGNOSTİK UI + bazı vetolar

| Algo | id | Veri | Ne ölçer |
|---|---|---|---|
| Volatilite Filtresi | `vol_filter` | fiyat | ATR stop/hedef (`stop=close−2.5·ATR`, `hedef=close+4·ATR`) + high_vol vetosu |
| Düşük Risk Momentum | `low_risk_momentum` | fiyat | Volatiliteye göre düzeltilmiş momentum + R² + sığ düşüş |
| Piotroski F-Skor | `piotroski_fscore` | fundamentals | 9-kriterli bilanço kalitesi (banka/sigorta hariç) |
| Kalite-Değer-Momentum | `quality_value_momentum` | fundamentals+fiyat | ROA + kazanç getirisi + momentum |
| **Değer (E/P+B/P)** | `value_composite` | fundamentals+fiyat | Kazanç getirisi + defter/piyasa, kesitsel avg-rank (banka/sigorta hariç) — Faz 4/H1 |
| **Brüt Kârlılık** | `gross_profitability` | fundamentals | Brüt kâr ÷ toplam aktif (Novy-Marx; banka/sigorta hariç) — Faz 4/H4 |
| **Düşük Volatilite** | `low_volatility` | fiyat | 120g gerçekleşen oynaklığın tersi (BAB long bacağı) — Faz 4/H5 |
| Analist Konsensüsü | `analyst_consensus` | analist | Hedef fiyat upside × öneri eğilimi |
| **Yabancı Akışı** | `foreign_flow` | İş Yatırım | Yabancı oranı değişimi (akıllı para). BIST'e özgü, yfinance'te yok |
| **Sermaye Sulandırma** | `dilution_flag` | İş Yatırım | Yakın bedelli artırım = sulandırma (olay-tarihli, PIT-güvenli) |
| **Banka Kalitesi** | `bank_quality` | TBB/seed | SYR/NPL/ROE/NIM/gider-gelir (sadece banka sektörü) |

Veriler yfinance (`fundamentals`, `analyst_data`) + **İş Yatırım** (`isyatirim_financials`,
`foreign_ratio_history`, `capital_events`; modül `modules/isyatirim`) + **TBB/seed**
(`bank_quarterly_ratios`; parser `modules/bank_data`) kaynaklarından ingest edilir.
**Banka Kalitesi artık açık** (seed'le 7 büyük banka; TBB Excel verilince genişler).
Sigorta hâlâ kapalı. Bir gözlem algosunun scoring'e terfisi yalnızca out-of-sample
backtest kanıtıyla olur (bkz. docs/BACKTEST.md kalibrasyon).
