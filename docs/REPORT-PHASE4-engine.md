# REPORT — Faz 4: Standart Backtest Ay-Bazlı Teşhis & Motor-Yükseltme Hipotezleri

> Tarihsel rapor: performans sayıları `2026-07-10-formula-audit-v2` öncesidir ve
> güncel kanıt olarak kullanılmaz. Güncel kurallar `docs/BACKTEST.md` içindedir.

**Tarih:** 2026-06-02 · **Tür:** SALT-OKUNUR ANALİZ (Mongo'ya yazılmadı, `backtest`/`compute-signals`
koşulmadı; yalnızca bu doküman yazıldı). · **Girdi:** `backtest_runs` en güncel doc
(`_id=6a1e4007…`, oluşturma 2026-06-02 02:29 UTC).

**Backtest penceresi:** 2023-05-26 → 2026-05-04 · 2.94 yıl · aylık rebalans · top-8 ·
sektör-cap 2 · 10 bps/yön slipaj · benchmark XU100 buy-and-hold.

**Tüm-dönem metrikleri (referans):**

| | Strateji | BIST100 |
|---|---:|---:|
| CAGR | **%67.3** | %47.5 |
| Toplam getiri | %353.9 | %213.7 |
| Sharpe | 1.73 | 1.55 |
| Maks. düşüş | **−%27.9** | −%17.7 |
| Volatilite (yıllık) | %32.7 | %27.1 |
| Kazanma oranı (ay) | %69.4 | %61.1 |
| Beta | 0.76 | — |
| Alpha (yıllık) | %27.7 | — |
| Excess CAGR | **+%19.8** | — |

> Bu, "garanti performans" değil; TRY-nominal geriye-dönük ölçüm. Tüm öneriler CLAUDE.md
> adopsiyon kuralına tabidir: **bir değişiklik ancak OOS'ta ≥0.10 Sharpe marjıyla default'u
> yenerse üretime girer.** ~36 aylık örnek 8+ ağırlık için istatistiksel olarak zayıftır.

---

## 1. Aylık değerlendirme (verdict tablosu)

Değerlendirme eşikleri **frontend ile birebir aynı** (`frontend/src/lib/format.ts` →
`rebalanceVerdict`), `excess = ret − benchmark_ret`:

- **FELAKET**: `excess ≤ −8%` **VEYA** `ret ≤ −10%`
- **KÖTÜ**: `excess ≤ −2%` **VEYA** (`ret < 0` iken `benchmark > 0`)
- **ŞAHESER**: `excess ≥ +8%` **VE** `ret > 0`
- **İYİ**: `excess ≥ +2%`
- **NÖTR**: aksi (−2% < excess < +2%)

**Verdict dağılımı (36 ay):** İYİ **11** · KÖTÜ **9** · NÖTR **8** · ŞAHESER **5** · FELAKET **3**.
Aylık ortalama excess **+%1.20** (medyan +%1.16, std %7.50) · excess>0 olan **21/36 ay**.
Regime: kayıtlı aylarda **hiç PANIC yok**; 2024-10 → 2025-06 arası **BEAR** etiketli (ama
bu blok güçlü performe etti), kalanlar **BULL**.

Sektör sütunu = o ay tek bir sektörde en çok kaç pick olduğu (cap=2 hep tutmuş;
**hiçbir ayda 3+ aynı sektör yok** → yığılma kontrolü çalışıyor).

| # | Tarih | ret | bench | excess | Verdict | Regime | Maks sektör | 8 pick (sektör kısaltmalı) |
|--:|---|---:|---:|---:|---|---|---|---|
| 1 | 2023-05-26 | +10.2% | +8.3% | +1.9% | NÖTR | BULL | Kimya×2 | SASA·BRSAN·BURCE·TMSN·GUBRF·SMRTG·THYAO·TTRAK |
| 2 | 2023-06-01 | +18.3% | +21.3% | −3.0% | **KÖTÜ** | BULL | GYO×2 | TTRAK·TRALT·PEKGY·TRGYO·YESIL·YYAPI·THYAO·VESTL |
| 3 | 2023-07-03 | +15.6% | +19.2% | −3.6% | **KÖTÜ** | BULL | Ulaşım×2 | THYAO·TTKOM·TAVHL·YKBNK·TTRAK·MAVI·TKNSA·ZOREN |
| 4 | 2023-08-01 | +21.1% | +12.4% | +8.7% | ŞAHESER | BULL | Finans×2 | TURSG·ZEDUR·LIDER·ISFIN·TUCLK·SAYAS·TTRAK·TATGD |
| 5 | 2023-09-01 | +4.9% | +5.4% | −0.5% | NÖTR | BULL | Perakende×2 | ULKER·SOKM·BRSAN·KLKIM·GWIND·CRFSA·ULAS·VESBE |
| 6 | 2023-10-02 | −5.6% | −11.3% | +5.7% | İYİ | BULL | GYO×2 | ZOREN·PSGYO·TURSG·SKBNK·TSKB·VERUS·PRZMA·TRGYO |
| 7 | 2023-11-01 | +8.8% | +6.6% | +2.1% | İYİ | BULL | Kimya×2 | KRGYO·FENER·POLTK·SANFM·VERUS·LIDER·KSTUR·EKIZ |
| 8 | 2023-12-01 | **−15.7%** | −5.0% | **−10.7%** | **FELAKET** | BULL | OtoYan×2 | SAMAT·EGEEN·YKBNK·BFREN·ICBCT·GUBRF·DOCO·CEMAS |
| 9 | 2024-01-02 | +22.5% | +13.4% | +9.1% | ŞAHESER | BULL | (1'er) | MAVI·TURSG·TCELL·PINSU·GARFA·BMSTL·NTGAZ·POLTK |
| 10 | 2024-02-01 | +3.1% | +5.2% | −2.1% | **KÖTÜ** | BULL | Telekom×2 | NTHOL·TTKOM·THYAO·GRSEL·POLTK·TCELL·ORGE·ZRGYO |
| 11 | 2024-03-01 | +2.8% | +0.7% | +2.1% | İYİ | BULL | BeyazEşya×2 | OYLUM·VESBE·TSGYO·YAYLA·KUTPO·RAYSG·CRFSA·EGEEN |
| 12 | 2024-04-01 | +10.0% | +11.5% | −1.5% | NÖTR | BULL | Ulaşım×2 | CLEBI·TTRAK·THYAO·AKENR·TSGYO·YKBNK·ZOREN·KUTPO |
| 13 | 2024-05-02 | +7.5% | +3.4% | +4.1% | İYİ | BULL | İnşaat×2 | YYAPI·MEGAP·VAKBN·MMCAS·TAVHL·TKFEN·YKBNK·ZOREN |
| 14 | 2024-06-03 | +2.8% | −2.0% | +4.8% | İYİ | BULL | Sigorta×2 | TCELL·TURSG·TSKB·VAKBN·RYGYO·TAVHL·ANHYT·ZRGYO |
| 15 | 2024-07-01 | **−13.6%** | +4.4% | **−18.0%** | **FELAKET** | BULL | Perakende×2 | MAVI·ULKER·BIMAS·**CCOLA**·RYGYO·TAVHL·FENER·KARSN |
| 16 | 2024-08-01 | −9.2% | −6.4% | −2.8% | **KÖTÜ** | BULL | Banka×2 | TSKB·TTKOM·SNGYO·ALBRK·BMSTL·IZINV·SAFKR·KATMR |
| 17 | 2024-09-02 | −8.1% | −7.5% | −0.6% | NÖTR | BULL | İnşaat×2 | RALYH·YKBNK·VERUS·EGGUB·SANFM·ENKAI·SNGYO·NTHOL |
| 18 | 2024-10-01 | −0.1% | −5.0% | +4.9% | İYİ | BEAR | MetalAna×2 | BURCE·BURVA·ENERY·EREGL·GARAN·JANTS·KZBGY·LIDER |
| 19 | 2024-11-01 | +9.7% | +9.0% | +0.8% | NÖTR | BEAR | Enerji×2 | AHGAZ·BANVT·EDIP·ENERY·GRSEL·IHYAY·KZBGY·LIDER |
| 20 | 2024-12-02 | −0.5% | +2.9% | −3.4% | **KÖTÜ** | BEAR | Sigorta×2 | AKGRT·AKSA·ANSGR·BERA·BMSCH·GRSEL·IHLAS·IHYAY |
| 21 | 2025-01-02 | −0.6% | −1.9% | +1.3% | NÖTR | BULL | Enerji×2 | ESEN·TURSG·GWIND·DAPGM·PRKME·MGROS·LIDER·RYGYO |
| 22 | 2025-02-03 | +4.4% | +1.4% | +3.0% | İYİ | BEAR | MetalAna×2 | BMSTL·KRDMA·MGROS·RALYH·SANFM·TTKOM·VAKBN·ASELS |
| 23 | 2025-03-03 | −2.9% | −3.9% | +1.1% | NÖTR | BEAR | Banka×2 | AKBNK·ASELS·BMSTL·DOCO·GARAN·SAFKR·ZRGYO·RALYH |
| 24 | 2025-04-02 | +17.6% | −3.7% | +21.3% | ŞAHESER | BEAR | Enerji×2 | ASELS·BIOEN·BORLS·CEMAS·CLEBI·DOHOL·ENKAI·ESEN |
| 25 | 2025-05-02 | +4.4% | −1.7% | +6.1% | İYİ | BEAR | MetalAna×2 | AHGAZ·BORLS·CEMAS·CEMTS·DAPGM·DMRGD·EDIP·EMKEL |
| 26 | 2025-06-02 | +14.8% | +11.9% | +2.9% | İYİ | BEAR | MetalAna×2 | AHGAZ·ALBRK·AYES·BMSTL·DMRGD·DOCO·EGGUB·EMKEL |
| 27 | 2025-07-01 | +1.5% | +6.6% | −5.1% | **KÖTÜ** | BULL | Banka×2 | SKBNK·SNGYO·RYGYO·GRSEL·TEZOL·ENERY·METRO·HALKB |
| 28 | 2025-08-01 | +19.4% | +5.0% | +14.4% | ŞAHESER | BULL | İnşaat×2 | DAPGM·NTGAZ·TGSAS·ISFIN·EMKEL·PSGYO·YAYLA·BMSTL |
| 29 | 2025-09-01 | −7.2% | −0.5% | −6.7% | **KÖTÜ** | BULL | Ulaşım×2 | SKBNK·PSGYO·EGGUB·GRSEL·GIPTA·METRO·KLKIM·DAPGM |
| 30 | 2025-10-01 | +5.9% | −1.4% | +7.3% | İYİ | BULL | GYO×2 | TATEN·AGESA·YGGYO·PEKGY·ECZYT·ASELS·HALKB·RALYH |
| 31 | 2025-11-03 | −4.6% | +0.5% | −5.1% | **KÖTÜ** | BULL | Enerji×2 | TURSG·IMASM·MAGEN·BMSCH·AKSEN·TDGYO·YYAPI·KLGYO |
| 32 | 2025-12-01 | +3.7% | +3.4% | +0.2% | NÖTR | BULL | Banka×2 | HALKB·VAKBN·TRALT·BMSCH·BMSTL·DITAS·GENTS·TDGYO |
| 33 | 2026-01-02 | +5.2% | **+18.5%** | **−13.2%** | **FELAKET** | BULL | MetalAna×2 | BMSCH·SARKY·ARSAN·YATAS·RALYH·PEKGY·MANAS·FRIGO |
| 34 | 2026-02-02 | +5.5% | −2.0% | +7.5% | İYİ | BULL | Banka×2 | AKBNK·KRDMB·SKBNK·GLYHO·GUBRF·SOKM·TOASO·RYGYO |
| 35 | 2026-03-02 | +11.3% | −3.1% | +14.4% | ŞAHESER | BULL | Kimya×2 | GUBRF·SKBNK·BAGFS·KRDMB·GEREL·ISGSY·MANAS·TRALT |
| 36 | 2026-04-01 | +7.0% | +11.1% | −4.1% | **KÖTÜ** | BULL | Enerji×2 | KRDMB·YGGYO·AYDEM·VERUS·POLHO·TUPRS·SAFKR·FRIGO |

**Hızlı okuma:**
- En kötü 3 excess ay: **2024-07 (−18.0%)**, **2026-01 (−13.2%)**, **2023-12 (−10.7%)** → üçü de FELAKET.
- En iyi 3: 2025-04 (+21.3%), 2025-08 (+14.4%), 2026-03 (+14.4%) → motorun "alfa-pompası" momentum-trend
  rejimlerinde çalışıyor; sorun **sıralı çöküş aylarında**.
- KÖTÜ aylarının çoğu "küçük negatif/küçük pozitif ama benchmark'ı tutturamadı" tipte (downside-capture
  problemi), 3 FELAKET ise **tek/çift hisse blow-up** kaynaklı (aşağıda).

---

## 2. Kötü/felaket ay teşhisi (sebep-sonuç)

Her FELAKET/KÖTÜ ayda pick-bazlı getiri katkısı ölçüldü (giriş `t`, çıkış `t_next`, 20 bps
round-trip dahil). En çok zarar ettiren pick'ler işaretlendi.

### 2.0 KRİTİK VERİ BULGUSU — CCOLA split artefaktı (2024-07 FELAKET'ini şişiriyor)
**`adj_close` bazı bölünmelerde geri-düzeltilmemiş.** Sistematik tarama (tüm tutma
pencerelerinde >%40 tek-gün `adj_close` hareketi) **3 vaka** buldu; bunlardan **yalnız
CCOLA gerçek bir artefakt**:

| Pick | Ay | Tek-gün hareket | Tanı |
|---|---|---:|---|
| **CCOLA** | 2024-07 | −%91 (814.94→75.40, **oran 10.81×**) | **Düzeltilmemiş bölünme (artefakt)** — yatay fiyat, temiz ~10.8:1 oranı |
| MANAS | 2026-01 | −%46 (18.11→9.69, yüksek hacim) | **Gerçek çöküş** (devam etti, ~10'da stabilize) |
| DITAS | 2025-12 | −%44 (47.80→26.70, hacim 2.97M) | **Gerçek çöküş** (1.79× → standart bölünme değil) |

**Etki:** 2024-07'de CCOLA, 8 pick'ten biri olarak **−%90.6** yazıldı. CCOLA'yı gerçekçi
bir değerle (akranları gibi ~+%4) değiştirince **ay getirisi −%13.6 → ~−%1.8'e** yükselir;
yani FELAKET tamamen kaybolup hafif KÖTÜ olur. **Bu, tüm 36 ayın en kötü excess'i (−%18) ve
maks-düşüş'ün (−%27.9) önemli bir parçasıdır.** → Bu bir strateji kusuru DEĞİL, **veri-pipeline
kusuru**. (Sebep→etki→hipotez: H0, aşağıda; en yüksek "gerçek" düzeltme.)

> Diğer iki vaka (MANAS, DITAS) gerçek tek-hisse blow-up'lar → strateji teşhisine dahil.

### 2.1 FELAKET — 2023-12 (ret −15.7%, excess −10.7%, BULL)
Pick'ler: SAMAT, EGEEN, YKBNK, BFREN, ICBCT, GUBRF, DOCO, CEMAS. En ağır sürükleyenler:
**SAMAT −%26.4, CEMAS −%23.2, EGEEN −%21.6, GUBRF −%14.3**; SAMAT/CEMAS küçük-orta cap sanayi/metal.
Yalnız DOCO (+%8.0) pozitif. **8/8 STRONG_BUY** etiketi → motor "tam ikna" olmuş ama ay
piyasa-geneli bir geri çekilmeydi (benchmark da −%5).
- **Sebep:** Saf momentum/trend pick'leri Aralık başı momentum-tepesinden topluca düzeltildi;
  hepsi aynı "yüksek-momentum/yüksek-beta" faktör ailesinden → ortak faktör maruziyeti, çapraz
  sigorta yok.
- **Etki:** STRONG_BUY etiketi downside'ı önlemedi (etiket sadece "ne kadar momentum", "ne kadar
  güvenli/ucuz" değil). Sektör-cap çalıştı (max OtoYan×2) ama **faktör-cap yok**.
- **Hipotez:** H1 (değer), H4 (kalite), H5 (düşük-vol) — momentumla negatif/zayıf korelasyonlu
  bir eksen olsa bu blok bu kadar tek-yönlü çökmezdi. H6 (residüel momentum) crash'i yumuşatır.

### 2.2 FELAKET — 2024-07 (ret −13.6%, excess −18.0%, BULL) — **çoğu artefakt**
Pick-bazlı: **CCOLA −%90.6 (ARTEFAKT)**, FENER −%20.5, RYGYO −%14.1, MAVI −%8.2; pozitifler
BIMAS +%10.7, KARSN +%6.2, TAVHL +%4.8, ULKER +%3.1.
- **Sebep:** Asıl sebep §2.0 — düzeltilmemiş bölünme. Artefakt çıkınca ay zaten hafif negatif
  (perakende/gıda defansifleri momentumla seçilmişti, benchmark +%4.4 ile ayrıştı → downside yok
  ama upside-capture düşük).
- **Etki:** Tek bir veri hatası bir ayı FELAKET yaptı; backtest'in en kötü excess'i ve maks-düşüş'ü
  buradan büyük pay alıyor.
- **Hipotez:** **H0 (veri düzeltme — bölünme/temettü adjust doğrulama).** İkincil: artefakt-sonrası
  hafif-KÖTÜ kısım için H1/H3 (downside/seçim kalitesi).

### 2.3 FELAKET — 2026-01 (ret +5.2%, excess −13.2%, BULL)
Bu ay **mutlak getiri pozitif (+5.2%)** ama benchmark **+18.5%** patladı → büyük negatif excess.
Pick-bazlı uçlar: **BMSCH −%44.2, MANAS −%43.8 (gerçek), PEKGY −%22.1, RALYH −%18.1**; ama
**SARKY +%127.0 (gerçek)**, ARSAN +%22.2, YATAS +%12.8 bunları telafi etti.
- **Sebep:** Aşırı dağılım (dispersion) — yüksek-momentum küçük-cap'lerde hem +127% hem −44%.
  Top-8 eşit-ağırlıkta tek bir +127% bir −44%'i dengeler ama **8 isim, geniş kuyruk** → ay,
  güçlü genel ralliyi (benchmark +18.5%) yakalayamadı çünkü pick'ler idiyosenkratik küçük-cap'ti.
- **Etki:** "ŞAHESER potansiyeli olan ay FELAKET" — yüksek-vol küçük-cap konsantrasyonu hem
  upside hem downside kuyruğu açıyor; küçük-n (8) bunu amortize edemiyor.
- **Hipotez:** H5 (düşük-vol tercihi kuyruğu daraltır), H7 (turnover/histeresis — bu ay turnover
  %87.5'ti, momentum-churn), H8 (sektör-nötr — Metal Ana×2 dahil yine küçük-cap metal/inşaat yığını).

### 2.4 KÖTÜ aylar (özet sebep-sonuç)
| Ay | ret/excess | Baş suçlular | Sebep deseni |
|---|---|---|---|
| 2023-06 | +18.3% / −3.0% | YYAPI −9.6, YESIL −6.6 | Güçlü ay, benchmark daha güçlü (upside-capture <1; TRALT/inşaat) |
| 2023-07 | +15.6% / −3.6% | (genel) | Aynı — boğada beta<1 geride bıraktı |
| 2024-02 | +3.1% / −2.1% | TTKOM −9.0, TCELL −4.9 | **Telekom×2** defansif-momentum seçimi rallide geride kaldı |
| 2024-08 | −9.2% / −2.8% | KATMR −30.5, SAFKR −18.9, IZINV −10.7 | Küçük-cap sanayi/oto-yan blow-up; 7/8 STRONG_BUY |
| 2024-12 | −0.5% / −3.4% | IHYAY −32.9, IHLAS −19.0 | **Holding/medya (IHLAS grubu) çöküşü**; BEAR'da momentum tuzakları |
| 2025-07 | +1.5% / −5.1% | TEZOL −25.2, SKBNK −19.9 | İki isim ayı yedi; ENERY +27 yetmedi (yüksek dağılım) |
| 2025-09 | −7.2% / −6.7% | DAPGM −21.2, METRO −15.5, SKBNK −13.2 | **Geniş momentum geri-dönüşü**; 8/8 STRONG_BUY, çoğu negatif |
| 2025-11 | −4.6% / −5.1% | IMASM −24.4, YYAPI −21.3, TURSG −11.5 | Küçük-cap sanayi/inşaat momentum-crash; 8/8 STRONG_BUY |
| 2026-04 | +7.0% / −4.1% | AYDEM −20.4, SAFKR −16.4 | Yüksek dağılım; KRDMB +76 telafi etti ama benchmark +11.1 |

**Ortak sebep desenleri:** (a) **upside-capture<1 boğa ayları** (beta 0.76 → güçlü rallide geride
kalmak yapısal, çoğu KÖTÜ "kötü" değil tasarım), (b) **tek/çift küçük-cap blow-up** (KATMR, TEZOL,
IMASM, AYDEM), (c) **8/8 STRONG_BUY iken topluca geri-dönüş** (momentum-crash; etiket downside'a kör),
(d) **yüksek dağılım** (aynı ay +127/−44) küçük-n'de amortize olmuyor.

---

## 3. Sistematik örüntüler

**Ö1 — Tek-faktör-ailesi maruziyeti (en yapısal sorun).** 8 skorlama faktörünün **tamamı
momentum/trend/teknik** ailesinden (`scoring/*`: momentum_12_1, trend_leaders, fifty_two_week,
sector_rotation_short, momentum_acceleration, mean_reversion_rsi, short_momentum_3_1,
relative_breakout). Combined skor yüksek olduğunda 8 pick **aynı riske** maruz → momentum
geri-döndüğünde (2023-12, 2025-09, 2025-11) **hepsi birlikte** düşüyor. Sektör-cap bunu
engellemiyor çünkü risk sektörel değil **faktörel**. → **H1/H4/H5/H6** (negatif-korelasyonlu eksen).

**Ö2 — "Momentum-crash" / V-dönüşlerinde downside (Daniel-Moskowitz deseni).** FELAKET/KÖTÜ
aylar yüksek-momentum tepelerinin hemen ardından kümeleniyor (2023-12 boğa-tepesi sonrası;
2024-07/08/09 art-arda; 2025-09→11). Vol-ölçekli/residüel momentum bu çöküşleri yumuşatır
(briefing §1.3, §3.3). → **H6 (residüel momentum)**, ayrıca **H5 (düşük-vol)** ve rejim-duyarlı
vol-hedefleme.

**Ö3 — Küçük-cap yüksek-vol kuyruk riski + küçük-n (eski top_n=8).** En kötü pick'ler tutarlı biçimde
küçük-orta cap, yüksek-ATR isimler (KATMR −30, TEZOL −25, IMASM −24, MANAS −44, BMSCH −44).
Top-8 eşit-ağırlıkta tek bir blow-up **−%5.5 ay-etkisi** (=−44%/8). 2026-01'de +127/−44 birlikte →
geniş kuyruk. `vol_filter` yalnız **veto/stop** için kullanılıyor; **skorda düşük-vol tercihi yok**.
→ 2026-06-03 deneyleri sonrası üretime alınan aksiyon: **top_n=12, sector_cap=2, ATR soft-ceza eşiği 5.5**.
H5 (düşük-vol skoru) hâlâ izleme adayı.

**Ö4 — Aşırı turnover (ölçülmüyor, doğru maliyetlenmiyor).** Aylar arası isim örtüşmesi
**ortalama %85.4, medyan %87.5** (sık sık 8/8 değişim). 10 bps slipaj var ama backtest maliyeti
**turnover'a bağlı değil** (her pick round-trip varsayılıyor; band/histeresis yok). BIST'te
küçük-cap spread yüksek → gerçek-dünya net getiri backtest'ten düşük olabilir. Sinyal-decay'e karşı
**no-trade bandı** yok. → **H7 (turnover ölçümü + histeresis)**.

**Ö5 — STRONG_BUY etiketi downside öngörmüyor.** En kötü aylar (2023-12, 2025-09, 2025-11)
**8/8 STRONG_BUY**. Etiket yalnız "momentum-ikna derecesi"; "kalite/değer/düşük-risk" boyutu
combined skora girmediğinden STRONG_BUY bir blow-up'ı dışlamıyor. Bu Ö1'in etiket-katmanındaki
görünümü. → H1/H4 skora girince STRONG_BUY daha "çok-faktör-doğrulanmış" olur.

**Ö6 — Sektör-cap çalışıyor; sektör yığılması SORUN DEĞİL.** Tüm 36 ayda max aynı-sektör=2
(cap tutuyor). Yani "sektör pile-up" bir sebep değil; ama **skor seviyesinde sektör-nötralizasyon**
yok → momentum doğal olarak güncel-kazanan sektör/temalara (küçük-cap metal-inşaat 2025-2026)
kayıyor; bu tema-riski sektör-cap'in altından sızıyor (örn. 2026-01 Metal Ana + İnşaat + Sanayi
küçük-cap'leri farklı "sektör" ama aynı "küçük-cap momentum teması"). → **H8 (sektör-nötr momentum)**,
sınırlı fayda.

**Ö7 — Rejim sınıflandırması kaba ve bazen ters.** 2024-10→2025-06 **BEAR** etiketliyken bu blok
en güçlü performe eden dönemlerden (2025-04 +21% excess BEAR'da). `classify_regime` yalnız
ATR-ratio + MA200; **PANIC hiç tetiklenmedi** (2024 yaz düşüşünde bile). BEAR-cap (49.99) bu
aylarda muhtemelen pick'leri gereksiz kısıtladı ya da etkisiz kaldı. → İyileştirme rejim-duyarlı
**faktör-ağırlık kayması** (briefing §3.3), ama parametre-overfit riski → düşük öncelik, gözlemde test.

**Ö8 — Downside-capture > upside-capture asimetrisi yok ama "boğada geride kalma" var.** Beta 0.76:
düşüşlerde iyi koruyor (2023-10 +5.7% excess, 2024-10 +4.9%, birçok BEAR ayı İYİ/ŞAHESER) ama
güçlü boğa aylarında (2023-06/07, 2026-01, 2026-04) geride kalıyor. Bu **tasarım gereği**
(düşük-beta + çöküş-koruması) ve kabul edilebilir; FELAKET'lerin asıl kaynağı Ö1-Ö4.

---

## 4. Hipotezler & öncelikli upgrade planı

Tümü **invariant-güvenli ve look-ahead-güvenli** (aşağıda her birinde işaretli). Adopsiyon kuralı
sabit: **OOS TEST Sharpe'ında default'u ≥0.10 marjla geçmezse GÖZLEMDE kalır.** Briefing'deki
H1–H9 menüsü temel alındı; teşhisle eşleştirildi. **Sıralama gerçeklik şansına göre.**

> **Dürüst uyarı (sample gücü):** 36 ay (calibration frame'lerde ~44 ay) 8+ ağırlık için
> istatistiksel olarak zayıf. Faz 2/3 dersi: yeni faktör/ağırlık **çoğu zaman OOS'ta default'u
> geçemez**. Aşağıda her madde için "adopsiyon olasılığı" dürüstçe işaretlendi; çoğunun
> **gözlemde kalması beklenir**. Hedef skoru şişirmek değil, savunulabilir bir iyileştirme bulmak
> **veya bulunamadığını kanıtlamaktır.**

---

### Öncelik 0 — **H0: Veri düzeltme (split/temettü adjust doğrulama)** [EN YÜKSEK — bu bir BUG]
- **Değişiklik:** `market_data` ingest'inde `adj_close`'un bölünme/bedelsiz için geri-düzeltildiğini
  **doğrula ve düzelt**. Tarama mantığı: tutma penceresinde tek-gün |Δadj_close|>%40 + temiz oran
  (örn. 10.81×) → düzeltilmemiş bölünme bayrağı. CCOLA (2024-08-01, ~10.8:1) kesin vaka.
  Önce bir **veri-bütünlük denetimi** (tüm semboller, tüm tarih) koş; düzeltilmemiş olayları listele.
- **Dosya(lar):** `backend/app/modules/market_data/repository.py` / ingest (yfinance adj mantığı);
  gerekiyorsa yeniden-çekme. (Bu görev READ-ONLY — sadece teşhis; düzeltme ayrı görevde.)
- **Beklenen etki:** 2024-07 FELAKET → hafif-KÖTÜ; **en kötü excess (−%18) ve maks-düşüş (−%27.9)
  düzelir**; tüm backtest metrikleri daha dürüst olur (CAGR muhtemelen hafif yükselir, maks-düşüş düşer).
- **OOS validasyon:** Düzeltme sonrası standart backtest'i yeniden koş (ayrı görevde); CCOLA ayının
  artefakt-temizlendiğini ve başka düzeltilmemiş olay kalmadığını doğrula.
- **Veri/look-ahead riski:** YOK (geçmiş kurumsal-olay düzeltmesi; look-ahead değil). **Bu bir
  doğruluk düzeltmesidir, adopsiyon kuralına tabi değildir.**
- **Adopsiyon olasılığı:** **%100 (bug-fix).** En yüksek "gerçek" değer.
- **Invariant:** Hiçbirini bozmaz (skor/etiket/combiner'a dokunmaz).

### Öncelik 1 — **H1: Değer faktörü (E/P + B/P) skorlamaya aday** [YÜKSEK beklenen değer]
- **Değişiklik:** Yeni `value_composite` = cross-sectional rank(E/P) ⊕ rank(B/P), E/P=NI/market_cap,
  B/P=(total_assets−total_liabilities)/market_cap, **PIT** (`release_date≤t`), banka/sigorta hariç
  (`EXCLUDED_SECTORS` deseni). **Önce gözlem-only**; sonra `calibrate-extended` ile 8→9 faktör OOS testi.
- **Dosya(lar):** yeni `algorithms/scoring/value_composite.py` (önce `observability/`),
  `strategy/builtin.py` (observability listesine), `backtest/calibration.py`
  (`EXTENDED_ADDED`'a ekle + `precompute_frames_extended` zaten fundamentals bağlıyor).
- **Beklenen etki (teşhise bağlanış):** Ö1/Ö5'i hedefler — momentumla negatif korelasyon (−0.5/−0.6)
  → 2023-12 / 2025-09 / 2025-11 gibi topluca-çöken momentum bloklarında çapraz-sigorta; BIST'in
  **en güçlü faktörü** (Gokcen 2023).
- **OOS validasyon:** 9-faktör frame TEST Sharpe vs 8f default ≥0.10; ayrıca tek-başına faktör IC
  (Spearman skor↔ileri-getiri), Harvey-Liu-Zhu **t>3** ara.
- **Veri/look-ahead riski:** **Düşük** — MaliTablo PIT mevcut (700 fundamentals, 952 isyatirim).
  Erken dönem (2023) fundamentals seyrek → o pencerede None; `missing_as_zero` doğru cezalandırır.
  Negatif-özsermaye/NI için **rank** (mutlak oran değil) + winsorize.
- **Adopsiyon olasılığı:** **Orta** — teorik önceliği en güçlü aday, ama 36-ay örnek + 2023 veri
  seyrekliği marjı zorlaştırabilir. **Yüksek-olasılıkla gözlemde başlar, belki adopte.**
- **Invariant:** Korunur — observability'de başlar (combined'a girmez); scoring'e ancak OOS-marjla.

### Öncelik 2 — **H3/H2: Cross-sectional standardizasyon (winsorize + rank/z), tüm faktörlere** [YÜKSEK, YAPISAL]
- **Değişiklik:** Şu an **yalnız momentum_12_1** cross-sectional rank'a çevriliyor (runner Faz 2);
  diğer 7 faktör **mutlak `score_high`/sert-kapı**. **H2 (alt-küme):** fifty_two_week, trend_leaders,
  sector_rotation_short, momentum_acceleration, short_momentum_3_1, relative_breakout çıktısını her
  rebalansta cross-sectional **percentile rank**'a çevir. **H3 (tam):** combine-öncesi ortak winsorize
  ([1,99] persentil) + rank-to-[0,100]. **z-score DEĞİL** (0-merkezleme combined ölçeğini ve 50/40/30
  etiketlerini bozar; rank-to-[0,100] None-cezası + ölçeği korur).
- **Dosya(lar):** `pipeline/runner.py` (Faz 2 rank bloğunu tüm scoring faktörlerine genelle),
  `backtest/calibration.py` (`_precompute` frame'leri aynı dönüşümü uygulamalı — şu an ham skor saklıyor).
- **Beklenen etki:** Faktör karşılaştırılabilirliği (TRY-nominal/rejim kaymalarına dayanıklılık),
  sert-kapıların yarattığı "ya ~0 ya None" davranışını yumuşatır → daha stabil combined; H1'in
  faktör-kıyasını da düzeltir.
- **OOS validasyon:** rank-versiyon vs mutlak-versiyon TEST Sharpe + turnover; aynı protokol.
- **Veri/look-ahead riski:** **Çok düşük** (fiyat-only, `at` anında cross-sectional).
  **Uygulama riski ORTA:** rank tüm faktörlere uygulanınca combined ölçeği kayabilir → `labels.py`
  (50/40/30) ve veto-cap (49.99) **yeniden kalibre + 20+ unit test güncellenmeli** (CLAUDE.md
  "labels'ı doğrulamadan değiştirme" — bu yüzden rank-to-[0,100] tercih, ölçek ~korunur).
- **Adopsiyon olasılığı:** **Orta-yüksek** — yapısal doğruluk artışı; H2 (yalnız rank, etiket
  kalibrasyonu gerektirmez) **düşük riskli ilk adım**, H3-tam daha temkinli.
- **Invariant:** rank-to-[0,100] + missing_as_zero paydası korunursa None≠0 ve combiner invariantı durur;
  etiketler kalibre edilirse 50/40/30 "doğrulamayla" değişir (yasak değil — "doğrulamadan" yasak).

### Öncelik 3 — **H5: Düşük-volatilite / düşük-beta faktörü skorlamaya aday** [ORTA-YÜKSEK]
- **Değişiklik:** `low_vol` = cross-sectional rank(−realized_vol) veya rank(−beta_XU100). `vol_filter`
  zaten ham vol/ATR hesaplıyor → bunu **scoring adayına** terfi et (gözlemde başla). Long-only
  "düşük-beta tercihi" (BAB long-bacağı). **Küçük ağırlıkla** (Faz 3 seyreltme dersi).
- **Dosya(lar):** yeni `algorithms/scoring/low_vol.py` (veya mevcut `low_risk_momentum` gözlem
  faktörünü baz al), `strategy/builtin.py`, `calibration.py` `EXTENDED_ADDED`.
- **Beklenen etki (teşhis):** **Ö3 (kuyruk riski) + Ö2 (crash)** doğrudan hedefi — yüksek-vol
  blow-up'ları (KATMR, TEZOL, IMASM, MANAS) skorda cezalandırır, kuyruğu daraltır; momentumla
  zayıf/negatif korelasyon → diversifikasyon; bear/panik dayanıklılığı.
- **OOS validasyon:** rejim-bazlı (BEAR/PANIC bloklarında katkı belirgin mi?) + TEST Sharpe + maks-düşüş.
- **Veri/look-ahead riski:** **Çok düşük** (fiyat-only). Risk: momentum-motorunu seyreltebilir → küçük ağırlık.
- **Adopsiyon olasılığı:** **Orta** — Faz 3'te `low_risk_momentum` zaten denenip OOS'ta default'u
  geçememişti; **muhtemelen yine gözlemde kalır**, ama düşük-vol *saf* formu (momentum-bileşeni
  olmadan) farklı sonuç verebilir.
- **Invariant:** Korunur (gözlemde başlar).

### Öncelik 4 — **H7: Turnover ölçümü + histeresis (no-trade bandı)** [ORTA, MALİYET-KORUMA]
- **Değişiklik:** (a) Backtest'e **turnover metriği** ekle (rebalanslar arası isim-değişim oranı;
  ölçtük: ort %85) ve **maliyeti turnover'a bağla** (yalnız değişen isimler round-trip ödesin —
  şu an hepsi ödüyor, ama band yokken fark küçük; band ile anlamlı). (b) **Histeresis:** mevcut
  pozisyonu satmak için combined'in BUY eşiğinin **belirgin altına** (örn. 35) düşmesini iste (tut-bandı).
- **Dosya(lar):** `backtest/engine.py` (turnover hesap + maliyet modeli + önceki-pick state),
  `pipeline/selection.py` (histeresis: önceki seçimleri parametre al), `calibration.py` `_period_returns`.
- **Beklenen etki (teşhis):** **Ö4** — gerçek-dünya net getiriyi korur (BIST küçük-cap spread),
  momentum-churn'ü (2026-01 gibi %87.5 turnover ayları) azaltır; sinyal-decay'e dayanıklılık.
- **OOS validasyon:** sat-eşiği ∈ {30,35,40} grid'i TEST net-CAGR + turnover; **tek bandı "kazandı"
  diye seçme — WF istikrar ara**.
- **Veri/look-ahead riski:** **Çok düşük.** Risk: band bir hiperparametre → overfit; az teorik değer.
- **Adopsiyon olasılığı:** Turnover **ölçümü %100 değerli** (raporlama, hemen ekle). Histeresis
  **orta** — net-getiriyi koruyabilir ama Sharpe-marjını geçmesi belirsiz; **önce ölç, sonra band**.
- **Invariant:** Korunur (engine/selection değişir; skor/combiner/etiket dokunulmaz). **Determinizm**:
  histeresis state-bağımlı olur ama (value,symbol) tie-break + sabit önceki-state ile deterministik kalır.

### Öncelik 5 — **H4: Gross-profitability kalite faktörü (H1 ile birlikte)** [ORTA]
- **Değişiklik:** `quality_gp` = cross-sectional rank(gross_profit/total_assets), PIT, banka/sigorta
  hariç. Tek başına VE H1 ile birlikte (8→9/10) test.
- **Dosya(lar):** yeni `algorithms/scoring/quality_gp.py` (gözlem), `builtin.py`, `calibration.py`.
- **Beklenen etki (teşhis):** **Ö1/Ö5** — "ucuz+karlı" (Novy-Marx) değer tuzaklarını filtreler;
  STRONG_BUY'ı çok-faktörle doğrular.
- **OOS validasyon:** H1 ile etkileşim (birlikte mi tek mi?); aynı protokol.
- **Veri/look-ahead riski:** Düşük (gross_profit+total_assets PIT mevcut). BIST'te RMW kanıtı *karışık*.
- **Adopsiyon olasılığı:** **Düşük-orta** — tek başına marjı geçmeyebilir; **değerle kombinasyonu
  daha umutlu ama yine de gözlemde kalması olası.**
- **Invariant:** Korunur (gözlemde başlar).

### Öncelik 6 — **H6: Residüel/idiyosenkratik momentum** [ORTA]
- **Değişiklik:** momentum_12_1'i XU100'e karşı 36-ay regresyon **residüellerinin** 12-1 birikimi
  ile **tamamla/değiştir**, sonra cross-sectional rank (A/B testi).
- **Dosya(lar):** `algorithms/scoring/momentum_12_1.py` (veya yeni `residual_momentum.py`), `calibration.py`.
- **Beklenen etki (teşhis):** **Ö2 (momentum-crash)** — ~yarı volatilite, benzer getiri, daha az
  crash → 2023-12 / 2025-09 / 2025-11 downside'ı yumuşar.
- **OOS validasyon:** standart-mom vs residüel-mom A/B; TEST Sharpe + maks-düşüş + crash-ayları.
- **Veri/look-ahead riski:** Düşük (fiyat-only). Risk: 36-ay regresyon lookback'i erken backtest
  penceresini daraltır (zaten ~14 ay isteniyor).
- **Adopsiyon olasılığı:** **Düşük-orta** — teorik olarak crash-azaltıcı ama momentum_12_1 zaten
  çekirdek ve iyi çalışıyor; residüel'in marjı geçmesi belirsiz.
- **Invariant:** Korunur.

### Öncelik 7 — **H8: Sektör-nötr momentum** [DÜŞÜK-ORTA]
- **Değişiklik:** Momentum/52w rank'ını **sektör-içinde** hesapla (min sektör-boyutu eşiği; küçük
  sektörler evren-geneline düşer).
- **Dosya(lar):** `pipeline/runner.py` (rank bloğu sektör-gruplu), `calibration.py`.
- **Beklenen etki (teşhis):** **Ö6** — tema-yığılmasını (küçük-cap metal-inşaat momentum) azaltır.
- **OOS validasyon:** sektör-nötr vs evren-geneli rank TEST Sharpe + tema-konsantrasyonu.
- **Veri/look-ahead riski:** Düşük. Risk: ~259 hissede bazı sektörlerde N<5 → gürültülü rank; eşik şart.
- **Adopsiyon olasılığı:** **Düşük** — sektör-cap zaten yığılmayı tutuyor (Ö6: max 2/sektör); marjinal.
- **Invariant:** Korunur.

### Altyapı (paralel) — **H9: Deflated/Probabilistic Sharpe + train/test embargo** [ORTA, ALTYAPI]
- **Değişiklik:** `calibration.py` karar adımına **Deflated Sharpe** (n_trials + skew/kurtosis cezası);
  train/test sınırına **embargo** (faktör lookback'i kadar). İleride CPCV.
- **Dosya(lar):** `backtest/calibration.py` (`run_calibration*` decision + `split`).
- **Beklenen etki:** H1–H8 kararlarını **sağlamlaştırır** — "binlerce aday taradık" seçim-yanlılığını
  sayısallaştırır (Faz 2/3'te tam bu yapılıyor, şu an gözle değerlendiriliyor).
- **OOS validasyon:** Kendi-doğrulayan (metodoloji); bilinen overfit varyantı (Faz 3 `ext_free`)
  üzerinde DSR'nin onu reddettiğini göster.
- **Veri/look-ahead riski:** YOK (yöntem). Düşük maliyet, yüksek araç-değeri.
- **Adopsiyon olasılığı:** **Yüksek** (altyapı; adopsiyon kuralından bağımsız) — gelecekteki tüm
  kararları güvenilir yapar.
- **Invariant:** Korunur (yalnız karar/validasyon katmanı).

---

### Önerilen uygulama sırası ve özet
1. **H0** (veri/split düzeltme — BUG; en yüksek gerçek etki, kurala tabi değil).
2. **H9** (validasyon altyapısı — sonraki tüm kararları güvenilir kılar; ucuz).
3. **H1** (değer — en yüksek teorik beklenen alfa, momentumla negatif korelasyon, PIT-güvenli).
4. **H2→H3** (standardizasyon — H2 düşük-riskli ilk adım, H3 etiket-kalibrasyonuyla yapısal).
5. **H5** (düşük-vol — Ö3 kuyruk riskini doğrudan hedefler).
6. **H7** (turnover ölçümü hemen; histeresis testle).
7. **H4, H6, H8** (kalite, residüel-mom, sektör-nötr — momentum/değer ailesini rafine eder; düşük adopsiyon şansı).

**Dürüst özet:** Backtest'in problemleri üç başlıkta — (1) **bir veri-bug'ı** (CCOLA, H0; en kolay
ve en yüksek-etki kazanç), (2) **tek-faktör-ailesi maruziyeti** (8/8 momentum → topluca çöküş;
H1/H4/H5/H6 ile çeşitlendir), (3) **yüksek turnover + küçük-cap kuyruk riski** (H5/H7). FELAKET'lerin
biri (2024-07) tamamen veri, biri (2026-01) yüksek-dağılım/benchmark-patlaması, biri (2023-12)
momentum-bloğu çöküşü. Sektör-yığılması ve rejim **sorun değil** (cap çalışıyor). Sample 36 ay →
H1–H8'in **çoğunun gözlemde kalması beklenir**; en yüksek "gerçek" şans **H0 (bug) > H9 (altyapı) >
H1 (değer)**.

---

## 5. Uygulanan değişiklikler + önce/sonra

### 5.1 H0 — Düzeltilmemiş kurumsal işlem (split/bedelsiz) tamiri  ✅ UYGULANDI

**Teşhis.** Tüm evren tarandı: **16 tek-gün adj_close sıçraması** [0.5, 2.0] bandı
dışında bulundu. BIST'te günlük fiyat limiti ±%10–20 olduğundan tek günde >2× hareket
**imkânsızdır** → bunlar yfinance'in geri-düzeltmediği kurumsal işlemlerdir (split/
bedelsiz/birleşme), gerçek getiri değil. En zararlısı **CCOLA 2024-08-01** (814.94→75.40,
temiz 10.81×): backtest 2024-07 ayında CCOLA'yı tutuyordu ve sahte **−%90.6** yazıyordu.
Diğerleri: KSTUR 26.2× (→ SYNTH_TURIZM 5.2×'e sızmış), KTLEV (2), FENER (3), POLHO,
BFREN, BJKAS, HEKTS, IDGYO, KRGYO, TUKAS, FRIGO. Hepsi **kalıcı** (geri dönmeyen) seviye
değişimi olarak doğrulandı (bad-tick değil).

**Kod.** Yeni `market_data/corporate_actions.py` (saf): `detect_events` (ileri+geri
süreksizlik koruması ile bad-tick'leri eler) + `back_adjust` (olaydan eski barları
oranla ölçekler → seri sürekli; idempotent). `market_data/ingest.py:repair_all_prices`
(yalnız değişen barları yazar, `ca_adjusted` flag'ler, audit log). Yeni CLI
`repair-prices`. Data Health'e **`price_discontinuity`** check'i + `count_price_discontinuities`
($setWindowFields) eklendi → bu hata sınıfı artık izlenir (repair sonrası yeşil).

**Çalıştırma.** `repair-prices` → 13 sembol / 16 olay düzeltildi; yeniden tarama **0**
kalıntı; tekrar koşu **0 olay** (idempotent). Ardından `compute-signals` (canlı momentum
de-korrupte) + standart `backtest` yeniden koşuldu.

**Önce → Sonra (standart 3yr backtest):**

| Metrik | Önce | Sonra | Δ |
|---|---|---|---|
| CAGR | %67.3 | **%73.8** | **+6.5pp** |
| Sharpe | 1.73 | **1.90** | +0.17 |
| Maks-düşüş | −%27.9 | **−%20.6** | **+7.3pp** |
| Excess CAGR | +%19.8 | **+%26.3** | +6.5pp |
| Final equity (1₺) | 4.54 | **5.08** | +0.54 |
| 2024-07 ayı getirisi | −%13.6 (FELAKET) | **−%4.8** | +8.8pp |

CCOLA, momentum'u düzeldikten sonra 2024-07 seçimlerinden çıktı (yerine MERIT). Maks-düşüşün
büyük kısmı (~7pp) sahte CCOLA çöküşüymüş → **bug performansı olduğundan KÖTÜ gösteriyordu**;
düzeltme gerçek (daha yüksek) performansı ortaya çıkardı. 2024-07 hâlâ benchmark'ın (+%4.4)
gerisinde (gerçek bir zayıf-ay; defansif tüketim seçimleri) ama artık felaket değil.

**Invariant doğrulaması:** Skor mantığı/ağırlık/eşik/veto **değişmedi** (yalnız girdi verisi
temizlendi) → None≠0, missing_as_zero, 50/40/30, veto 49.99, gözlem-faktör izolasyonu aynen
korunur. Look-ahead güvenli: back-adjust yalnız kurumsal-işlem oranını geçmişe uygular (ileriye
bilgi taşımaz). Determinizm korunur. `ruff` temiz, `pytest` 92 geçti (5 yeni: `test_price_artifacts.py`).

### 5.2 Diğer hipotezler — durum

| Hipotez | Karar | Gerekçe |
|---|---|---|
| **H0** veri/split tamiri | ✅ **Adopte** | Bug; OOS kuralına tabi değil. En yüksek gerçek etki (yukarıda). |
| **H9** Deflated/Probabilistic Sharpe + embargo | 🔭 Sonraki faz | Ucuz, kararları sağlamlaştırır; ama bir motor davranış değişikliği değil — validasyon altyapısı olarak ayrı ele alınmalı. |
| **H1** Değer faktörü (E/P+B/P, kesitsel, PIT) | 🔭 Gözlem adayı | En yüksek beklenen alfa; ama Faz 2/3 disiplini: scoring'e ancak OOS'ta default'u **≥0.10 Sharpe** marjla geçerse girer. 36-ay örneklem 8+ ağırlık için zayıf → büyük olasılıkla gözlemde kalır. `quality_value_momentum` zaten değer+kaliteyi gözlemde taşıyor. |
| **H2/H3** Kesitsel standardizasyon (winsorize+rank) | 🔭 Sonraki faz | Yapısal; 50/40/30 etiketlerini ve 49.99 veto tavanını yeniden kalibre etmeyi gerektirir (invariant #3) → ayrı, dikkatli bir çalışma. |
| **H5** Düşük-vol/beta, **H7** turnover/histeresis, **H4/H6/H8** | 🔭 Gözlem/ölçüm | Kuyruk riskini/maliyeti azaltabilir; istatistiksel güç yetersiz, önce ölçüm (turnover) + gözlem. |

**Sonuç:** Faz 4 motor-yükseltmesinin somut kazancı **H0 veri-bütünlüğü tamiri**: gerçek bir
bug bulundu, düzeltildi, doğrulandı; standart backtest artık doğru (CAGR %73.8, maks-düşüş
−%20.6) ve bu hata sınıfı Veri Sağlığı modülünde kalıcı olarak izleniyor. Diğer faktör
hipotezleri proje disiplinine (overfit etme, yalnız OOS-marjla adopte et) sadık kalınarak
gözlem/sonraki-faz olarak işaretlendi — 36 aylık örneklem bunları güvenle adopte etmek için
istatistiksel olarak yetersiz.
