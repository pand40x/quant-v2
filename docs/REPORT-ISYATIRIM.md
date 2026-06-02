# İş Yatırım + Banka Verisi → Motor (Uygulama Raporu)

**Tarih:** 2026-06-02 · docs/research/{isyatirim-data, bank-insurance-data}.md
araştırmalarının uygulamaya geçirilmesi.

## Ne yapıldı

Yeni modül **`modules/isyatirim`** (source/models/repository/ingest) — İş Yatırım'ın
(resmî olmayan) AJAX endpoint'leri canlı doğrulandı ve ingest edildi:

| Endpoint | Ne | Sonuç | PIT |
|---|---|---|---|
| `Data.aspx/MaliTablo` (anonim) | Bilanço+gelir+nakit (itemCode eşlemeli) | **952 mali tablo / 239 sembol** (4yıl) → `isyatirim_financials` | ✅ `available_at = dönem-sonu + 75g` |
| `getScreenerDataNEW` (session) | Yabancı oranı + değişim (ID 40/44/45) | **572 sembol günlük snapshot** → `foreign_ratio_history` | Snapshot (ileriye dönük seri) |
| `GetSermayeArttirimlari` (session) | Temettü + bedelli/bedelsiz | **3419 olay / 256 sembol** (374 bedelli) → `capital_events` | ✅ Olay-tarihli |

Sayı parse uyarısı çözüldü: screener **nokta-ondalıklı string** ("22.06") döndürüyor;
parser "önce düz float" mantığıyla düzeltildi (yoksa nokta binlik sanılıp 22.06→2206 oluyordu).

## Yeni gözlem (observability) faktörleri — `combined_score`'a girmez

- **`foreign_flow`** — yabancı oranı 1H/1A değişimi (akıllı para akışı). BIST'e özgü,
  yfinance'te yok. 249 sembolde aktif. Canlı/gözlem (tarihçe biriktikçe backtest açılır).
- **`dilution_flag`** — son 24 ayda bedelli artırım = sulandırma (olay-tarihli, PIT-güvenli).
  23 sembolde <100 (yakın sulandırma). Temiz = 100.
- **`bank_quality`** — SYR/NPL/ROE/NIM/gider-gelir kompoziti, **sadece banka sektörü**.
  Yeni modül `modules/bank_data` + genişletilmiş `BankRatio` (period_end/available_at PIT).

DIAGNOSTİK paneli artık **8 gözlem faktörü** gösteriyor (5 → 8). Hisse detayında
banka için bank_quality + foreign_flow + dilution_flag; sanayi için fundamental faktörler.

## Banka & Sigorta (kullanıcı: "sen çek")
- **bank_quality açıldı** — seed `bank_ratios.csv` ile 7 büyük banka (AKBNK/GARAN/YKBNK/
  ISCTR/VAKBN/HALKB/SKBNK) çalışıyor (`EXCLUDED_SECTORS`'tan banka çıkmadı; faktör sektör
  filtresiyle sadece bankaya uygulanıyor).
- **TBB auto-fetch dürüstlük notu:** TBB sitesi erişilebilir ama per-banka "Seçilmiş
  Rasyolar" çalışma kitabı **statik .xlsx linki olarak sunulmuyor** (JS rapor görüntüleyici /
  verisistemi.tbb.org.tr rapor-API'si). Bu yüzden `modules/bank_data` bir **TBB Excel
  parser'ı + CLI** (`ingest-bank-ratios`) içeriyor: `data/seed/tbb_*_YYYYQn.xlsx` bırakılınca
  Türkçe kolonları eşleyip %→kesir normalize edip PIT damgalı ingest eder. Güvenilir
  otomatik indirme verisistemi rapor-API'sinin tersine mühendisliğini gerektiriyor (sonraki iş).
- **Sigorta** düşük öncelik (araştırmada solvency'nin sadece Haz/Ara açıklandığı not edildi) —
  scaffold dışı bırakıldı.

## Yeni CLI / koleksiyonlar
- CLI: `ingest-isyatirim` (foreign+capital+financials), `ingest-bank-ratios` (TBB).
- Koleksiyonlar: `isyatirim_financials`, `foreign_ratio_history`, `capital_events`;
  `bank_quarterly_ratios` (PIT alanları eklendi).

## Doğrulama
- 32/32 unit test (6 yeni: faktör None-gating, banka-only, tr-number parse), ruff temiz,
  frontend build exit 0. compute-signals 261 sembol; yeni faktörler dolu, görsel teyitli.

## Uyarılar
- İş Yatırım endpoint'leri resmî değil; şema değişebilir, SSL verify kapalı, hız makul tutuldu.
- Screener/financials cari değerleri **look-ahead'li** → yalnızca canlı/gözlem; backtest'e
  yalnız PIT-damgalı veriler (MaliTablo available_at, capital_events tarihi) girebilir.
- Yeni gözlem faktörlerinin scoring'e terfisi yalnız OOS backtest marjıyla (combiner
  invariantı: yeni scoring faktörü → 50/40/30 yeniden kalibre).
