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
uv run python -m app.cli ingest-listings          # resmi BIST ilk işlem / kot dışı tarihleri (PIT evren)
uv run python -m app.cli repair-prices            # düzeltilmemiş split/bedelsiz tamiri (ingest SONRASI şart)
uv run python -m app.cli ingest-fundamentals      # fundamentals + analist (gözlem algoları)
uv run python -m app.cli compute-signals          # canlı sinyaller
uv run python -m app.cli backtest                 # standart 3yr backtest
uv run python -m app.cli calibrate                # ağırlık kalibrasyonu (train/test + walk-forward)
uv run uvicorn app.api.app:app --port 8011        # API
uv run pytest                                      # DB'siz unit testler (238; CI: ruff check + pytest)

# Frontend (Node 22+, ported "Trader-Pro" terminal — dark default + light toggle)
cd frontend && npm install && npm run dev          # VITE_API_BASE_URL=http://localhost:8011 (default)
```
MongoDB: `mongodb://localhost:27017`, DB `quant_v2`. Dev için
`docker compose -f deploy/docker-compose.dev.yml up -d` (container `quant-v2-mongo`, mongo:7).
CI (`.github/workflows/ci.yml`): backend ruff+pytest; frontend `npm ci`, audit, lint, test.

## GÜNCEL DURUM — 2026-07-10 formül/metodoloji denetimi (aşağıdaki Faz bölümlerinden ÖNCE gelir)
Aşağıdaki `Faz 2-6d` ve `Session handoff` bölümleri **tarihsel kayıttır**; içlerindeki
CAGR/Sharpe/maks-düşüş rakamları denetim ÖNCESİ metodolojiyle üretildi ve güncel diye sunulmaz
(`backtest/methodology.py` `METHODOLOGY_VERSION` eski kanıtı gizler).
- Scoring **6 faktör** (`strategy/builtin.py`: momentum_12_1, trend_leaders, fifty_two_week,
  sector_rotation_short, relative_breakout_vs_index, residual_momentum); ağırlıklar
  **geçici/devralınmış**, "revalidated" diye anılmaz. Gözlem algoları `builtin.py`'da 15 adet
  (Faz 4'teki "11/12 gözlem" sayısı bayat).
- Benimseme kapısı artık kronolojik TRAIN/VALIDATION/TEST + embargo, Sharpe marjı ≥0.10 **ve** etkin-DSR ≥0.90
  (docs/BACKTEST.md). Yeni ağırlık ancak `performance_evidence_valid=true` olunca
  (resmi kotasyon kapsamı + tarihsel sektör sınıfı) → sırayla `calibrate` → `backtest` → `weight-ab`.
  Bugün `sector_history_safe=false` olduğu için `false` döner.
- Güncel sonuç README'ye/CLAUDE.md'ye yazılmaz; `/api/backtest/latest` ve Backtest sayfasından okunur.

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
- Frontend = eski `bist-quant-scanner`'dan **port edilen "Trader-Pro" terminali**
  (tanstack-router dosya-tabanlı + react-table + shadcn/cva + sonner; React 18). Prod:
  `npm run build` = `tsc -b && vite build`. `lib/api.ts` bir **adapter**: v2 backend
  uçlarını (picks/scanner/history/algorithms/health/track-snapshot/quotes) bu app'in
  beklediği şekillere map'ler. Sayılar tr-TR locale. **Dark varsayılan + light toggle —
  ikisi de birinci sınıf** (HSL token sistemi, `data-theme`).
- `bank_quality_veto` + banka/sigorta gözlem algoları kapalı (point-in-time veri yok;
  sonraki oturumlarda sağlanacak). `fundamentals.ingest.EXCLUDED_SECTORS` bunu uygular.

## Kapsam
**Var (Faz 1+2):** canlı sinyal motoru, standart 3yr backtest, **ağırlık kalibrasyonu/
validasyonu** (train/test + walk-forward, `calibrate` CLI + Backtest sayfasındaki
"Bu sonuçlara neden güvenebilirim?" bölümü), 4 gözlem
algosu (low_risk_momentum, piotroski_fscore, analyst_consensus, quality_value_momentum)
+ fundamentals/analist ingest, API, frontend (Backtest [+validasyon/güven bölümü] +
Monitör + Hisse Detayı + Veri Sağlığı). **Sonraki:** banka/sigorta veri+algo, Telegram bildirim, çoklu strateji.

## Kalibrasyon (Faz 2-3 bulgusu)
Ağırlıklar **kalibre edildi ama değiştirilmedi**: serbest optimizasyon overfit eder
(TRAIN↑↑, TEST↓); varsayılan literatür ağırlıkları out-of-sample en robust. Ağırlık
ancak OOS'ta açık marjla kazanırsa benimsenir (`calibration.py`, `calibration_runs`).
**Faz 3 deneyi:** vol_filter + low_risk_momentum + quality_value_momentum'u scoring'e
eklemek (11-faktör) de OOS'ta default'u geçmedi → benimsenmedi, gözlemde kaldılar
(`calibrate-extended` CLI, `experiment="11factor"`). ~44 aylık gözlem 8-11 ağırlık için
istatistiksel olarak zayıf. Detay: docs/REPORT-PHASE2.md, docs/REPORT-PHASE3-experiment.md.

## Faz 4 (veri sağlığı, determinizm, motor düzeltme)
- **Veri Sağlığı modülü** (`modules/data_health` + `GET /api/health/data` + "Veri Sağlığı" sayfası):
  12 kaynağın varlık/kapsam/tazelik/şema/PIT/çapraz-doğrulama/cron-koşu sağlığı yeşil/sarı/kırmızı.
  Salt-okunur, saf check'ler (DB'siz test). docs/PLAN-DATA-HEALTH.md, REPORT-DATA-HEALTH.md.
- **Kurumsal-işlem tamiri** (`repair-prices` + `modules/market_data/corporate_actions`): yfinance'in
  geri-düzeltmediği split/bedelsiz artefaktları (tek-gün >2× = BIST-imkânsız; 16 olay, CCOLA 10.8×)
  back-adjust edilir → backtest+momentum doğru. **Her ingest sonrası çalıştır.** Data Health'te
  `price_discontinuity` check'i ile izlenir. docs/REPORT-PHASE4-engine.md.
- **Determinizm** kanıtlandı (3× bit-aynı; docs/REPORT-DETERMINISM.md) + regresyon testi +
  iki tie-break sıkılaştırması (signals/dilution repository).
- **Diagnostik** sektöre duyarlı (banka→bank_quality; sanayi→piotroski/qvm; sigorta→ikisi de değil).
  Waterfall: veto insanlaştırma (`lib/vetos.ts`) + renkli kapsam rozeti + başlık verdict.
- **Quant yöntem brifingi** docs/BRIEFING-QUANT-METHODS.md (scoring faktörleri hep momentum/trend
  ailesinden → değer/kalite/düşük-vol scoring'de yok; değer BIST'in en güçlü faktörü). H1/H3/H5 vb. gözlem/sonraki-faz
  (36-ay örneklem zayıf; yalnız OOS-marjla adopte). Cron+monitör: docs/PLAN-CRON-MONITORING.md.
- **H1 değer faktörü (brifing → uygulandı):** `value_composite` (E/P+B/P **kesitsel avg-rank**,
  PIT, banka/sigorta hariç) **gözlem** olarak eklendi (runner momentum gibi kesitsel ranklıyor;
  `calibrate-value` CLI → deney `9factor_value`). OOS: Sharpe +0.04 < 0.10 → **benimsenmedi,
  gözlemde** (IC +0.046, t=1.37; 44-ay zayıf). Yan-düzeltme: `signals/compute.py:_merge_funds`
  field-level birleştirme yfinance `shares`'ini koruyor → value+qvm canlı kapsam **6→234/261**.
  DIAGNOSTİK artık 9 gözlem faktörü.
- **H9 validasyon rigoru (brifing → uygulandı):** Probabilistic + Deflated Sharpe (Bailey-LdP,
  scipy'siz normal CDF/ppf) + train/test **embargo**. Adopsiyon artık **çift kapı**: OOS marj
  ≥0.10 **VE** DSR ≥0.90. Kanıt: 8-faktör kalibrasyonda en iyi aday PSR 0.98 ama **DSR 0.66**
  (4457 deneme deflate) → default korundu (seçim yanlılığı cezalandırılır). `calibrate` ve
  `calibrate-value` kararları PSR/DSR raporluyor.
- **H2/H3/H4/H5 test edildi (`calibrate-factors`):** 8 faktörü kesitsel **rank** (H2, OOS Sharpe
  1.60) ve **z-score** (H3, 1.29) yapmak default'u (2.28) **DÜŞÜRDÜ** → mevcut mutlak-eşik+kapı
  tasarımı bu örneklemde daha iyi (brifing prior'ının tersi, OOS ile çürütüldü). **Gross-profitability
  + düşük-volatilite** (H4+H5) yeni gözlem faktörleri eklendi; 10-faktör OOS 2.20 < default → DSR 0.67
  → benimsenmedi. H1–H5 hiçbiri OOS+DSR çift kapısını geçemedi. Detay: docs/BRIEFING-QUANT-METHODS.md §6.
- **H6/H7/H8 test edildi (`calibrate-briefing`):** **residüel momentum** (piyasaya-arındırılmış 12-1,
  Blitz-Huij-Martens) kampanyanın çift kapıyı geçen **TEK** hipotezi — 3 zaman-bloğunun hepsinde
  default'u geçti (ADD tam-dönem 1.65 vs 1.49; DSR 0.975, 4457-deneme deflate; look-ahead güvenli).
  H8 sektör-nötr + H7 histeresis geçmedi (H7 turnover ölçümü ~%48 aylık). **Residüel momentum
  SCORING'E BENİMSENDİ** (kullanıcı onayı + tam-backtest doğrulamasıyla): scoring artık **9 faktör**
  (residüel momentum %3 ham ağırlık, kesitsel-rank, combiner Σ=1.03'e normalize eder); tam 3yr
  backtest %73.8→**%83.3** CAGR / 1.90→**2.11** Sharpe / −%20.6→**−%17.2** maks-düşüş, etiketler sağlam
  (max combined ~72, dağılım normal). DIAGNOSTİK artık **11 gözlem faktörü.** docs/BRIEFING-QUANT-METHODS.md §7.

## Faz 6d (2026-07-07): stop nakdi PPF kuralı BENİMSENDİ
- Ay içi stop satışının bedeli T+2'de nakde döner; aynı gün PPF'e park edilir,
  sonraki ayın sepet alım gününde PPF satılır (iade T+0). `stop_cash_ab`
  araştırması (%45/yıl varsayımı, `settings.ppf_annual`): boşta bekletmeye
  karşı **+9.2pp CAGR** (6.28x→7.26x), MaxDD −17.1%→−16.1%, Sharpe 2.83→3.05;
  T+0 teorik tavanı +11.1pp (T+2 maliyeti ~1.9pp). Resmi horizon/kanıt motoru
  stop bacağını bu kuralla modelliyor (`run_horizon_backtests` →
  `ppf_annual`); panel risk/cash kuralları ve stop aksiyon metinleri güncel.
  Faiz rejimi değişince `ppf_annual`'ı güncelle — sonuç oranla doğrusal.
- Rotasyon araştırması (`rotation_ab`): "kârlıyı taşı" (carry_winners) tam
  yenilemeye karşı KAYBEDİYOR (−10pp CAGR, turnover avantajına rağmen);
  carry_overlap ≡ full_replace (matematiksel özdeşlik). Mevcut kural kalıyor.

## Faz 6c (2026-07-06): robust_shrunk_0.5 ağırlıkları BENİMSENDİ
- Temiz motor (t+1 + ham-rank + gerçek skip + dürüst MaxDD) üzerinde çift
  kapıyı geçen İLK aday: kalibrasyon OOS Sharpe 2.67 vs 2.54 (marj ≥0.10) +
  DSR 0.98 (4153 deneme). Tam backtest A/B (`weight-ab` CLI →
  `weight_ab_runs`): CAGR %59.8→%76.1, Sharpe 1.46→1.81, MaxDD
  −26.5%→−18.3%, hiçbir metrikte taviz yok. Kullanıcı onayıyla `builtin.py`'a
  ×1.03 ölçekli yazıldı (ölçek combined'ı DEĞİŞTİRMEZ — payda Σw; sadece
  Σ=1.03 defter düzeni korunur). Gelecek ağırlık değişikliği için süreç:
  `calibrate` çift kapısı → `weight-ab` tam A/B → kullanıcı onayı.
- Aylık panel geçmiş-ay modu: canlı kotasyon yalnız cari ayda; geçmiş aylar
  ay-sonu kapanışıyla, stop taraması `[giriş, ay sonu)` sınırlı, monitor
  fiyatı ay-sınırlı ADJUSTED panel kapanışı (bayat snapshot ölçek karışması
  — ISGSY — fallback'e indirildi).

## Faz 6b (2026-07-06): motor denetimi düzeltmeleri (4 kritik)
- **Kesitsel rank HAM feature üzerinden:** momentum_12_1 skoru +%50'de 100'e
  kırpılır; kırpılmış skoru ranklamak doymuş bloğu ALFABETİK sıralıyordu
  (BIST'te blok büyük). `runner.py` artık `mom_12_1` / `resid_mom_12_1`
  feature'larını ranklıyor. Skoru ranklamaya geri DÖNME.
- **12-1 gerçekten son ayı atlar:** `monthly_resample` yarım kalan cari ay
  kovasını düşürür — önceden ay-başı rebalance'larda faktör 12-0'a dönüşüyordu
  (iloc[-2] = dünkü kapanış). Tatil-sonu edge'i docstring'de.
- **Kalibrasyon + diagnostics t+1 dolum:** `_precompute` fwd_ret etiketi ve
  underperform pick-return'leri artık motorla aynı t+1 konvansiyonunda.
  2026-07-06 ÖNCESİ tüm calibration_runs bias'lı dolumla üretildi — eski
  koşularla yeni koşuları karşılaştırma.
- **MaxDD başlangıç sermayesinden:** `metrics.py` eğrisinin başına 1.0 eklendi
  (ilk dönemde başlayan düşüş artık sayılıyor; Calmar da düzeldi).

## Faz 6 (2026-07-06): t+1 fill + yapışkan stop + dinamik kanıt
- **t+1 execution:** sinyal 18:55'te t kapanışından üretilir; DOLUM ertesi işlem
  gününün kapanışıdır (`engine._next_trading_day`; horizon da aynı). Aynı-gün
  kapanış dolumu = look-ahead (v1'de "v1.1" olarak düzeltilmişti, rewrite geri
  getirmişti). Etki ölçüldü: 3yr CAGR ~aynı (%91.3→%91.5), Sharpe 2.26→2.12 —
  bias vardı ama bu evrende getiri şişirmiyormuş. Panelde `entry_price/stop_price`
  açılış snapshot'ından SONRAKİ ilk kapanışa çıpalanır (`_apply_t_plus_1_fill`;
  taze ayda `entry_basis=signal_close_pending_fill` + warning).
- **Yapışkan stop:** `build_stop_monitor` ay içi kapanış serisini tarar
  (`_historical_stop_breach`); geçmişte kapanışta stop'a inen pozisyon fiyat
  toparlasa da `stopped` kalır (kural: satıldı, para nakitte). Picks'e
  `stopped_out/stop_exit_date` yazılır; canlı sepet P/L'i pozisyonu stop
  fiyatında dondurur (`monthly-strategy-stats.ts`).
- **Dinamik kanıt:** haftalık backtest cron'u standart koşudan sonra
  `snapshot_horizon_runs()` ile horizon×stop A/B'sini `horizon_runs`
  koleksiyonuna yazar; `/strategy/monthly` evidence'ı SON snapshot'ın 1-aylık
  çiftinden kurar (hardcoded literal kaldırıldı — bayat sayı sunma). Güncel
  sonuç: 1A ufukta stop %10 HER metriği iyileştiriyor (6.92x→7.56x, DD
  −23.8%→−19.2%, Sharpe 2.54→3.00) — eski hardcoded blok tersini söylüyordu.

## Frontend tema & araştırma
- **Trader-Pro terminal** (port): MarketPulse gauge + etiket donut + Signal Tower
  master-detail (sticky sidebar: trade-setup slider + waterfall) + algo-ikon çipleri.
  Signal Tower kartları **canlı fiyat** (batch `/api/quotes` günlük sinyalin üzerine
  bindirilir → fiyat + 1g intraday) + 1g/5g/1ay değişim bandı + günlük bar. **Dark
  varsayılan + light toggle** (her ikisi de tam kalibre). Nav v2-destekli sayfalara
  uzlaştırıldı: Monitör + Backtest + Veri Sağlığı (Advisor/Portföy/Lab/Doğrulama/Track
  kaldırıldı). Sağlık skoru artık **6-bileşenli `modules/health` motoru** (rel-strength,
  momentum, işaretli-trend-R², düşüş direnci, hacim, düşük-vol; eski 3-eşit-ortalamanın yerine).
- Veri genişletme araştırmaları **uygulandı** (docs/REPORT-ISYATIRIM.md): `modules/isyatirim`
  (MaliTablo financials anonim, yabancı-oranı snapshot + sermaye olayları session'lı) → yeni
  gözlem faktörleri `foreign_flow`, `dilution_flag`; `bank_quality` (banka, seed 7 + TBB parser
  `modules/bank_data`). CLI: `ingest-isyatirim`, `ingest-bank-ratios`. Yeni koleksiyonlar:
  isyatirim_financials, foreign_ratio_history, capital_events. DIAGNOSTİK artık 11 gözlem faktörü (Faz 4).
  İş Yatırım resmî olmayan endpoint (SSL verify kapalı, cari değerler look-ahead'li → canlı/gözlem;
  PIT'e yalnız MaliTablo available_at + capital_events tarihi girer). TBB per-banka Excel statik
  link değil → parser hazır. **2026-06-03 veri temizliği:** TBB resmi `2024 Yıllık - Seçilmiş
  Rasyolar` `.xls` dosyası `data/seed/tbb_secilmis_rasyolar_2024.xls` olarak alındı; parser artık
  `.xls` + yıllık çok-sheet formatını destekliyor (`2024Y`, available_at=2025-06-29 konservatif).
  `bank_quarterly_ratios`: 27 satır = 7 IR seed + 10 İşY UFRS ROE/ROA + 10 TBB resmi yıllık; PIT
  ihlali 0. TSB sigorta şirket tabloları resmi sayfada var ama indirme akışı kullanıcı bilgisi/OTP
  içeriyor; otomatik sigorta ingest hâlâ açık iş.
- **Yabancı oran tarihçesi:** kaynaklar cari-değer veriyor; gerçek tarihçe yok (İşY HisseTekil'de
  yabancı alanı yok, MKK JS portal). Geçici: `backfill-foreign` (chg_1w/1m'den ~1h/1ay nokta
  rekonstrüksiyonu, ince) + günlük snapshot ileri-biriktirme. Gerçek backfill ertelendi
  (memory: project-open-foreign-backfill — İşY PDF arşivi / MKK e-data). foreign_flow şimdilik gözlem.
- (GÜNCEL DURUM Faz 5'te değişti → **6-faktör**; bkz. aşağıdaki 2026-06-09 handoff'u.)
- Standart backtest (Faz 4, **9-faktör** — H6 residüel momentum scoring'e eklendiğinde):
  **CAGR %83.3 · Sharpe 2.11 · maks-düşüş −%17.2 · excess +%35.7** (8-faktör repair-sonrası
  %73.8/1.90/−20.6 idi; residüel momentum OOS+DSR geçip benimsendi). (Faz 4: CCOLA
  vb. 16 düzeltilmemiş bedelli/split artefaktı `repair-prices` ile temizlendi.) Önceki %67.3 /
  −%27.9, 2024-07'de tutulan CCOLA'nın sahte −%90 çöküşünü içeriyordu → bug performansı
  OLDUĞUNDAN KÖTÜ gösteriyordu. (İlk %84 Koza-fix öncesiydi.) docs/REPORT-PHASE4-engine.md.

## Session handoff — 2026-06-03
Detaylı kısa hafıza: docs/SESSION-MEMORY-2026-06-03.md.

- Bu repo **v2 / ikinci build** kabul edildi; eski v1 repo path'i:
  `/Users/ppp/Desktop/bist-quant-scanner`.
- v1-v2 backtest kıyası aynı dönem için yapıldı (`2023-05-26 → 2026-05-04`,
  aylık rebalance, top-8, 10 bps slippage, 0 komisyon, equal-weight):
  **v2 BIST'i açık ara daha iyi yeniyor**. v1 CAGR %55.5, BIST100 %47.5
  (+8.0 puan); v2 CAGR %83.3, BIST100 %47.5 (+35.7 puan). v1'in kendi
  motor benchmark'u BIST100 değil eşit-ağırlıklı evren; bu yüzden kıyas
  yorumlanırken metodoloji notu korunmalı.
- 2026-06-03 UI polish commit'i main'e merge edildi:
  `49d9706 refactor: polish monitor ui and health signals`.
- Monitor kararları: MarketPulse bağımsız hero değil, header'da küçük `MP`
  chip; footer bilgi bandı kaldırıldı; Signal Tower kartları yoğun/taranabilir
  kalmalı; Trade Setup üstündeki seçili-hisse hero özeti kaldırıldı.
- Signal Tower kart kararları: skor ticker'ın solunda, sağlık chip'i sağda;
  health chip metni `güçlü(83)` gibi, `/100` yok; günlük barın altında
  "önceki/şimdi" yazıları yok, fiyatlar barın iki yanında; narrative metni
  muted bilgi bandı içinde; 5g/1ay sabit ölçülü badge; 1g canlı değişim
  fiyatın altında belirgin ama ayrı tonal chip.
- Hisse detay kararı: ticker hover tooltip'i yok. Şirket tam unvanı yfinance
  `longName/displayName/shortName` üzerinden backend'e `company_name` olarak
  gelir ve hisse detay başlığında ticker'ın altında görünür.
- Sağlık skoru UI bandı güncel: `80-100 güçlü`, `60-79 sağlıklı`, `35-59 dikkat`,
  `0-34 zayıf`. 70 artık güçlü değil, sağlıklı.

## Session handoff — 2026-06-03 (devam: prod deploy + motor düzeltmeleri)
- **CANLI: https://quant.anilsahin.tr** (Dokploy, TLS, GitHub `pand40x/quant-v2`@main
  autoDeploy, 9 cron). **v1'den tam izole** (benzersiz `quant_v2_backend`/`quant_v2_mongo`
  servis adları + pinned `quant_v2_mongo_data` volume — paylaşılan dokploy-network'te genel
  `backend`/`mongo` adları V1'le çakışıp frontend'i V1 backend'ine yönlendiriyordu). Detay:
  [[reference-dokploy]] + docs. Dokploy API: `settings.getOpenApiDocument`.
- **`fifty_two_week` ÖLÜ FAKTÖRDÜ → düzeltildi** (Faz 1'den beri 0/261 ateşliyordu):
  (1) proximity `adj_close`'u HAM 52h-zirveyle kıyaslıyordu (auto_adjust=False → high ham),
  (2) 52h-zirveyle çelişen hacim-surge gate'i (rvol>1.2, ~%1 geçer). Düzeltildi → 34/261.
  **Temiz A/B OOS (3 kayan pencere) çift-kapı geçti** → benimsendi. Standart backtest:
  lokal **CAGR ~%103 / Sharpe 2.16 / maxDD −%15.8** (ölü-faktör baseline %77.6 idi), prod
  **%95.9** (kısmi yfinance kapsamı). CLAUDE.md'deki ÖNCEKİ %83.3/2.11 sayıları **fix öncesi**.
- **bank_ratios PIT** düzeltildi: legacy IR-seed satırları `available_at=None` idi (%25.9);
  `bootstrap_bank_ratios` artık period_end'den türetip bugüne cap'leyerek backfill ediyor
  (elimizdeyse → public now, look-ahead yok). null→0, kaynak yeşil.
- **TBB 2024 banka rasyoları** Codex oturumundan getirildi: seed `.xls` + parser (`.xls`/yıllık)
  + xlrd; capital_events health düzeltmesi (büyük pozitif bedelsiz/temettü parse hatası değil).
  Prod **Data Health: 7 yeşil / 3 amber / 2 kırmızı** (kalan: analyst — yfinance BIST analist
  alanı %69 boş, fetch hatası değil; calibration_runs — aylık cron henüz koşmadı).
- **`health_score` GÖZLEM olarak eklendi** (6-bileşenli health motoru). Scoring adopsiyonu
  test edildi, **benimsenmedi**: flat 0.05 volatil dönemde maxDD'yi −7p kesip Sharpe'ı
  artırıyor AMA güçlü boğada ~5 CAGR/0.10 Sharpe drag → katı tüm-hava kapısını geçmiyor;
  **rejim-koşullu (BULL-dışı) BAŞARISIZ** — `classify_regime` reaktif (düşüşten sonra BEAR
  işaretliyor → defansif tilt çok geç). DIAGNOSTİK artık **12 gözlem faktörü**.

## Session handoff — 2026-06-09 (Faz 5: kanıta dayalı motor upgrade)
Detay: docs/REPORT-PHASE5-ENGINE-UPGRADE.md. Araştırma harness'ı: `backend/research/`
(izole; üretim `app/` yalnız builtin/registry ağırlıkları + metrics.py ile değişti).
- **Scoring 9→6 faktör.** Üç zayıf faktör skorlamadan çıkarıldı (gözlemde kaldı):
  `momentum_acceleration` (IC −0.044, t=−2.09 anlamlı negatif), `mean_reversion_rsi`
  (gürültü), `short_momentum_3_1` (gürültü). Serbest kalan **0.11 ağırlık tamamen
  `residual_momentum`'a verildi (0.03→0.14)**. Σağırlık 1.03 sabit → combiner paydası +
  50/40/30 etiketler korunur. **Çift-kapıdan geçti** (OOS test Sharpe +0.26; DÜRÜST DSR
  0.959 @1500 deneme — ilk 0.999 iddiası sr_var artefaktıydı, red-team yakaladı, düzeltildi).
- **Etki (tam 45-ay):** PF 2.34→2.50, Sharpe 1.90→1.96, Sortino 2.28→2.36, Calmar
  3.45→4.33, maxDD −27.9→−24.7%, CAGR +10.6pp. Üretim 3yr: CAGR %91.1→%95.1, maxDD
  −15.3→−14.5%, aylık win %75→%80.6, Sharpe ~sabit 2.34. 194 test geçer.
- **Güven MÜTEVAZI, kesin değil:** marj ~0.5–1 SE (45 ay, 0 PANIC), paired MC ~%87.
  Edge'in ~%27'si tek aydan; top-8'de negatif (üretim top-12). Düşük-riskli, ekonomik
  olarak gerekçeli reweight → `adopt_with_caveats`. Geri almak da savunulabilir; metrik
  gerilemesi yok diye tutuldu.
- **Test edilip REDDEDİLENLER (kanıtla):** `sector_rotation_short`'u düşürmek (negatif
  IC'ye rağmen combiner'da taşıyıcı; OOS −0.74), naif stop/trailing (gerçekçi gap-through
  dolumla getiri+PF düşürür), vol-target/rejim-derisk, serbest ağırlık opt. (1343-aday
  geniş arama: adoptable=0). Baseline OOS-frontier'a yakın; bu, sağlamlığının kanıtı.

## "Yapma" listesi
- ❌ Algoritmada `score=0` döndürme — `None`.
- ❌ `labels.py` eşiklerini doğrulamadan değiştirme.
- ❌ Combiner'ı `renormalize`'a çevirme (eksik faktörlü hisseleri 100'e şişirir).
- ❌ Backtest'i farklı timerange'lerle koşma — standart 3 yıl.
- ❌ Bu dosyadaki tarihsel Faz rakamlarını (CAGR/Sharpe) güncel sonuç gibi alıntılama.
- ❌ Backtest sonucunu "garanti performans" gibi sunma (TRY nominal; bkz. docs/REPORT.md).
- ❌ Repository dışında Beanie/Mongo'ya dokunma (modülerliği kırar).
- ❌ Kalibre ağırlıkları in-sample sonuca göre benimseme — sadece out-of-sample marjla.
- ❌ Gözlem algosunu **OOS-marj + DSR kanıtı OLMADAN** `scoring_algos`'a koyma. (Residüel momentum/H6
  bu kanıtla terfi etti — istisna değil, kuralın kendisi: yalnız çift-kapıyı geçen benimsenir.)
