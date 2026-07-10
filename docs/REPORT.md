# BIST Quant Scanner — Backtest Raporu

> **TARİHSEL / GÜNCEL KANIT DEĞİL:** Bu rapordaki sayılar
> `2026-07-10-formula-audit-v2` öncesi evren, formül ve yürütme motoruyla üretildi.
> Güncel metodoloji için `docs/BACKTEST.md` esas alınmalı; ingest-listings → calibrate
> → backtest yeniden koşulmadan aşağıdaki performans değerleri kullanılmamalıdır.

> **⚠️ GÜNCELLEME (Faz 4, 2026-06):** Güncel standart koşu (**9-faktör** — H6 residüel momentum
> scoring'e eklendi): **CAGR %83.3 · Sharpe 2.11 · maks-düşüş −%17.2 · excess +%35.7/yıl** vs
> BIST100 %47.5 / 1.55. (Residüel momentum öncesi 8-faktör repair-sonrası %73.8 / 1.90 / −%20.6.) Faz 4'te yfinance'in
> geri-düzeltmediği **16 split/bedelsiz artefaktı** (`repair-prices`) temizlendi — en zararlısı
> 2024-07'de tutulan **CCOLA**'nın sahte −%90 çöküşüydü; bu, eski %67.3 / −%27.9 sayısını
> performanstan DÜŞÜK gösteriyordu (maks-düşüşün ~7 puanı bu tek artefakttı). Detay:
> docs/REPORT-PHASE4-engine.md. (Aşağıdaki ayrıntılı sayılar **ilk, Koza ticker-fix öncesi**
> koşudandır.) Determinik ve look-ahead-safe; canlı API/frontend güncel sayıyı gösterir.

**Strateji:** `momentum_breakout` (8 faktörlü, `missing_as_zero` combiner)
**Pencere:** 2023-05-26 → 2026-05-04 · **2.94 yıl** · 36 aylık rebalance
**Evren:** BIST ~259 likit sembol (Tekstil/Teknoloji/Çimento/İlaç-Sağlık hariç, bankalar dahil)
**Kurallar:** top-8 sektör-bilinçli, eşit ağırlık, aylık rebalance, slippage 10bps/yön, komisyon 0, look-ahead-safe
**Benchmark:** XU100 al-tut

---

## 1. Özet — strateji vs BIST100

| Metrik | Strateji | BIST100 | Fark |
|---|---:|---:|---:|
| Toplam getiri | **+500.8%** | +213.7% | +287 puan |
| CAGR | **84.0%** | 47.5% | **+36.5 puan** |
| Sharpe (rf=0) | **1.76** | 1.55 | +0.21 |
| Yıllık oynaklık | 38.7% | 27.1% | +11.6 puan |
| Maks. düşüş | -27.9% | -17.7% | -10.2 puan |
| Aylık kazanç oranı | 72.2% | 61.1% | +11 puan |
| Beta | 0.91 | 1.00 | — |
| **Alpha (yıllık, Jensen)** | **+33.9%** | — | — |

1 TL → strateji **6.01 TL**, BIST100 **3.14 TL** (2.94 yılda). Strateji 36 ayın
**22'sinde** BIST100'ü yendi; 26'sında pozitif getirdi.

## 2. Sermaye eğrisi (yıl sonu, başlangıç=1.00)

| Tarih | Strateji | BIST100 |
|---|---:|---:|
| 2023-12 | 2.39 | 1.75 |
| 2024-12 | 2.54 | 2.11 |
| 2025-12 | 4.09 | 2.43 |
| 2026-05 | **6.01** | 3.14 |

2024 strateji için yatay bir yıl (momentum whipsaw'ları); asıl ayrışma 2025-2026'da
geldi.

## 3. En iyi / en kötü aylar

**En iyi:**
- 2023-06 **+40.1%** (BIST +21.3%) — TTRAK, PEKGY, TRGYO, THYAO
- 2024-01 +22.5% (BIST +13.4%) — MAVI, TURSG, TCELL, PINSU
- 2023-08 +21.1% (BIST +12.4%)

**En kötü:**
- 2023-12 **-15.7%** (BIST -5.0%)
- 2024-07 -13.6% (BIST **+4.4%** — momentum tersine döndüğünde en zayıf nokta)
- 2024-08 -9.2% (BIST -6.4%)

Strateji yukarı momentumda BIST'i ezici biçimde yener; ani rejim dönüşlerinde
(2024-07) geride kalır — momentum stratejilerinin klasik imzası. Veto kademesi ve
boyutlandırma bu ayların şiddetini sınırlar ama sıfırlamaz.

## 4. En sık seçilen hisseler (36 ay içinde)

BMSTL(7), TURSG(6), LIDER(6), THYAO(5), TTRAK(5), YKBNK(5), SKBNK(5), GRSEL(5),
RYGYO(5), RALYH(5), GUBRF(4), TTKOM(4). Sektör-bilinçli cap sayesinde tek sektöre
yığılma yok (banka, sigorta, GYO, sanayi, ulaşım karışık).

## 5. Dürüstlük notları (kritik)

- **Getiriler TRY nominal.** 2023-2026 Türkiye'de yıllık enflasyon ~%45-65
  bandındaydı; reel getiriler nominalin epey altında. BIST100'ün kendisi de yüksek
  nominal getirdi (+47.5% CAGR). Bu yüzden anlamlı olan mutlak sayı değil,
  **BIST'e göre +36.5 puan alpha ve daha yüksek Sharpe**'tır.
- **`bank_quality_veto` kapalı** — yalnızca güncel banka oranı (2026Q1) elde;
  point-in-time tarihçe olmadan geçmişe uygulamak look-ahead olurdu. Banka pickleri
  (YKBNK, SKBNK) bu yüzden vetolanmadan geçti. Faz 2'de point-in-time oranla açılır.
- **Ağırlıklar başlangıç hipotezi** — eski build'den. Bu motor onları doğrulamak
  için var; "garanti performans" değildir.
- **Veri kaynağı yfinance** (adj_close, temettü dahil total return). 261/263 sembol
  başarıyla çekildi (KOZAA, KOZAL düştü).

## 6. Tekrar üretim

```bash
cd backend
uv run python -m app.cli bootstrap --period 5y   # veri (bir kez)
uv run python -m app.cli backtest                # standart 3yr backtest
```
Sonuç `backtest_runs` koleksiyonuna yazılır ve `/api/backtest/latest` →
frontend "Backtest Raporu" sayfasında görselleşir.
