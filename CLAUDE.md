# CLAUDE.md — BIST Quant Scanner (quant-v2)

Kişisel, tek-kullanıcılık BIST swing-trade tarayıcısı. Akademik quant faktörlerini
birleştirip her gün ~259 hisseyi tarar, sıralı bir "al" listesi + standart 3 yıllık
backtest üretir. **Modüler monolith.**

## Çalıştırma
```bash
# Backend (Python 3.12, uv)
cd backend
uv sync
uv run python -m app.cli bootstrap --period 5y    # veri çek (yfinance → Mongo quant_v2)
uv run python -m app.cli ingest-fundamentals      # fundamentals + analist (gözlem algoları)
uv run python -m app.cli compute-signals          # canlı sinyaller
uv run python -m app.cli backtest                 # standart 3yr backtest
uv run python -m app.cli calibrate                # ağırlık kalibrasyonu (train/test + walk-forward)
uv run uvicorn app.api.app:app --port 8011        # API
uv run pytest                                      # DB'siz unit testler (20)

# Frontend (Node 22+, light theme, full-width)
cd frontend && npm install && npm run dev          # VITE_API_BASE=http://localhost:8011
```
MongoDB: `mongodb://localhost:27017`, DB `quant_v2`. Mevcut docker container
`quant-v2-mongo` (mongo:7) port 27017.

## Mimari (detay: docs/ARCHITECTURE.md)
`core` (config/db/clock) · `domain` (saf tipler) · `modules/{market_data, universe,
algorithms, strategy, pipeline, backtest, signals, fundamentals, isyatirim, bank_data}`
· `api` · `cli`.
- Beanie/Mongo **yalnızca** `*/repository.py`'lerde. Algoritmalar & pipeline saf.
- `domain/` hiçbir I/O import etmez. Algoritmalar `compute(ctx) -> AlgorithmResult`.

## Değişmez invariant'lar (BOZMA)
1. **`score=None ≠ 0`** — algoritma uymayınca None döner, asla 0.
2. **`missing_as_zero`** combiner: payda hep tüm scoring ağırlıkları; eksik faktör
   atılmaz. Sistemin kalbi (`strategy/combiners.py`).
3. **Etiket eşikleri 50/40/30** — `missing_as_zero` aralığına kalibre; keyfi değiştirme.
4. **Veto tavanı 49.99 < 50** — vetolanan pick STRONG_BUY'dan BUY'a düşmeli.
5. **Look-ahead disiplini** — her şey `at` üzerinden, `df[df.index <= at]`.
6. **Determinizm** — sıralama tie-break `(value, symbol)`.
7. **Backtest standart** — tek sabit timerange **3 yıl** (`config.backtest_years`).
   Vary etme; karşılaştırılabilirlik için sabit.

## Teknik notlar
- **Beanie 2.x** motor'ü bıraktı → `pymongo.AsyncMongoClient` +
  `Document.get_pymongo_collection()`. `init_beanie`'ye pymongo client'ı geçilir.
- Frontend prod: `npm run build` = `tsc -b && vite build`; `tsc -b` kullanılmayan
  değişkende (TS6133) patlar. Prod smoke için her zaman tam `npm run build`.
- Frontend **React 18'e pinli** (`react@^18.3.1`); Vite scaffold 19'a kaçar — sabit tut.
  `lucide-react@0.456.0` pinli (latest bayat fork'a düşüyordu). Sayılar tr-TR locale
  (virgüllü ondalık). Tema light, full-width — dark mode geri getirme.
- `bank_quality_veto` + banka/sigorta gözlem algoları kapalı (point-in-time veri yok;
  sonraki oturumlarda sağlanacak). `fundamentals.ingest.EXCLUDED_SECTORS` bunu uygular.

## Kapsam
**Var (Faz 1+2):** canlı sinyal motoru, standart 3yr backtest, **ağırlık kalibrasyonu/
validasyonu** (train/test + walk-forward, `calibrate` CLI + Validasyon sayfası), 4 gözlem
algosu (low_risk_momentum, piotroski_fscore, analyst_consensus, quality_value_momentum)
+ fundamentals/analist ingest, API, frontend (Backtest + Monitör + Hisse Detayı +
Validasyon). **Sonraki:** banka/sigorta veri+algo, Telegram bildirim, çoklu strateji.

## Kalibrasyon (Faz 2-3 bulgusu)
Ağırlıklar **kalibre edildi ama değiştirilmedi**: serbest optimizasyon overfit eder
(TRAIN↑↑, TEST↓); varsayılan literatür ağırlıkları out-of-sample en robust. Ağırlık
ancak OOS'ta açık marjla kazanırsa benimsenir (`calibration.py`, `calibration_runs`).
**Faz 3 deneyi:** vol_filter + low_risk_momentum + quality_value_momentum'u scoring'e
eklemek (11-faktör) de OOS'ta default'u geçmedi → benimsenmedi, gözlemde kaldılar
(`calibrate-extended` CLI, `experiment="11factor"`). ~44 aylık gözlem 8-11 ağırlık için
istatistiksel olarak zayıf. Detay: docs/REPORT-PHASE2.md, docs/REPORT-PHASE3-experiment.md.

## Frontend tema & araştırma
- **Dark tema** mevcut (toggle, localStorage `quant-theme`, `darkMode:class`, anti-flash
  inline script index.html'de, lightweight-charts tema-duyarlı). Light hâlâ varsayılan.
- Veri genişletme araştırmaları **uygulandı** (docs/REPORT-ISYATIRIM.md): `modules/isyatirim`
  (MaliTablo financials anonim, yabancı-oranı snapshot + sermaye olayları session'lı) → yeni
  gözlem faktörleri `foreign_flow`, `dilution_flag`; `bank_quality` (banka, seed 7 + TBB parser
  `modules/bank_data`). CLI: `ingest-isyatirim`, `ingest-bank-ratios`. Yeni koleksiyonlar:
  isyatirim_financials, foreign_ratio_history, capital_events. DIAGNOSTİK artık 8 gözlem faktörü.
  İş Yatırım resmî olmayan endpoint (SSL verify kapalı, cari değerler look-ahead'li → canlı/gözlem;
  PIT'e yalnız MaliTablo available_at + capital_events tarihi girer). TBB per-banka Excel statik
  link değil → parser hazır, dosya `data/seed/tbb_*_YYYYQn.xlsx` bırakılınca genişler.
- **Yabancı oran tarihçesi:** kaynaklar cari-değer veriyor; gerçek tarihçe yok (İşY HisseTekil'de
  yabancı alanı yok, MKK JS portal). Geçici: `backfill-foreign` (chg_1w/1m'den ~1h/1ay nokta
  rekonstrüksiyonu, ince) + günlük snapshot ileri-biriktirme. Gerçek backfill ertelendi
  (memory: project-open-foreign-backfill — İşY PDF arşivi / MKK e-data). foreign_flow şimdilik gözlem.
- Standart backtest güncel: **CAGR %67.3** (ilk %84 Koza-fix öncesiydi; TRALT evrene
  girince 2023-06 outlier'ı düştü — docs/REPORT.md notu).

## "Yapma" listesi
- ❌ Algoritmada `score=0` döndürme — `None`.
- ❌ `labels.py` eşiklerini doğrulamadan değiştirme.
- ❌ Combiner'ı `renormalize`'a çevirme (eksik faktörlü hisseleri 100'e şişirir).
- ❌ Backtest'i farklı timerange'lerle koşma — standart 3 yıl.
- ❌ Backtest sonucunu "garanti performans" gibi sunma (TRY nominal; bkz. docs/REPORT.md).
- ❌ Repository dışında Beanie/Mongo'ya dokunma (modülerliği kırar).
- ❌ Kalibre ağırlıkları in-sample sonuca göre benimseme — sadece out-of-sample marjla.
- ❌ Gözlem algosunu (piotroski/analyst/qvm/low_risk) `scoring_algos`'a koyma — DIAGNOSTİK.
