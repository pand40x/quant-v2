# BRIEFING — Proven Equity-Quant Methods vs. quant-v2 Engine

> **TARİHSEL ARAŞTIRMA KAYDI:** Faktör kampanyaları ve sayısal sonuçlar
> `2026-07-10-formula-audit-v2` öncesine aittir. Güncel üretim faktörleri için
> `docs/ALGORITHMS.md`, güncel doğrulama protokolü için `docs/BACKTEST.md` geçerlidir.
> Özellikle aşağıdaki H7 turnover/histeresis sayıları geçersizdir: eski simülatör
> stop+PPF frame getirisinden maliyeti tersine kurmaya çalışıyor ve taşınan
> pozisyonun giriş/stop durumunu korumuyordu; H7 çalışma hattı emekliye ayrıldı.

**Tarih:** 2026-06-02 · **Tür:** ARAŞTIRMA (kod değişmedi; yalnızca bu doküman yazıldı).
**Amaç:** Sanayide ve akademide kanıtlanmış hisse-quant yöntemlerini, **quant-v2** (BIST
swing tarayıcı) motorunun mevcut hâline karşı konumlandırmak; her yöntem için
"var / kısmen / eksik / eklenebilir" + **BIST-fizibilite** değerlendirmesi; ve ayrı bir
"motor-yükseltme" görevini besleyecek **önceliklendirilmiş, test edilebilir hipotezler**
üretmek.

> Bu, bir kalibrasyon/araştırma dokümanıdır, "garanti performans" iddiası değildir.
> Tüm önerilerin benimsenme kuralı CLAUDE.md ile aynıdır: **bir değişiklik ancak
> out-of-sample'da (OOS) net marjla kazanırsa üretime girer.** Serbest optimizasyon
> overfit eder (TRAIN↑ TEST↓ — bkz. docs/REPORT-PHASE2.md, REPORT-PHASE3-experiment.md).

---

## 0. Mevcut motorun özeti (kanıt için kaynak dosyalar)

Çekirdek dosyalar: `backend/app/modules/algorithms/scoring/*`,
`backend/app/modules/algorithms/observability/*`,
`backend/app/modules/strategy/combiners.py`, `…/strategy/builtin.py`,
`backend/app/modules/pipeline/runner.py`, `…/pipeline/selection.py`,
`backend/app/modules/backtest/engine.py`, `…/backtest/calibration.py`,
`backend/app/domain/labels.py`, `…/algorithms/regime.py`.

**Skorlayan 8 faktör (hepsi momentum/trend/teknik ailesinden):**

| Faktör | Ağırlık | Aile | Standardizasyon |
|---|---:|---|---|
| `momentum_12_1` (Jegadeesh-Titman 12-1) | 30.5% | Momentum | **Cross-sectional percentile rank** (runner Faz 2) |
| `trend_leaders` (EMA50/200 + RS + ADX) | 22% | Trend | Mutlak `score_high` + sert kapılar |
| `fifty_two_week` (George-Hwang 52w high) | 17.5% | Momentum/anchor | Mutlak `score_high` + kapılar |
| `sector_rotation_short` (5g para akışı) | 17.5% | Trend/rotasyon | Mutlak, [25,75] satüre |
| `momentum_acceleration` | 7% | Momentum türevi | Mutlak |
| `mean_reversion_rsi` | 2% | Kısa reversal | Mutlak (z-düzeltmeli) |
| `short_momentum_3_1` | 2% | Momentum | Mutlak |
| `relative_breakout_vs_index` | 1.5% | Trend/kırılım | Mutlak |

**Bağlam:** `regime` (BULL/BEAR/PANIC/UNKNOWN) + `vol_filter` (ATR stop/hedef + high-vol veto).

**Gözlem-only (combined_score'a GİRMEZ):** `piotroski_fscore`, `quality_value_momentum`
(ROA + earnings-yield + 6ay momentum), `analyst_consensus`, `low_risk_momentum`,
`foreign_flow`, `dilution_flag`, `bank_quality`.

**Birleştirici:** `missing_as_zero` → `combined = Σ(skor·w) / Σ(tüm skorlama ağırlıkları)`.
Eksik faktör paydadan atılmaz (0 pay verir). **Eşitlik-ağırlık** literatür prior'ı;
serbest optimize **edilmez**. Etiketler 50/40/30. Veto tavanı 49.99 < 50.

**Portföy:** sektör-cap'li eşit-ağırlık top-8, **aylık** rebalans, 10 bps slipaj/yön.
Turnover/decay/half-life kontrolü yok. Look-ahead disiplini `at`/`release_date<=t` ile.

**Validasyon:** tek 60/40 train/test + 3-fold walk-forward + **≥0.10 Sharpe** adopsiyon
marjı. Deflated/Probabilistic Sharpe veya CPCV **yok**.

**Veri kısıtları (kritik):** ~259 hisse · TRY-nominal · PIT fundamentals İş Yatırım
MaliTablo'dan (`release_date = period_end + 90g`; alanlar: net_income, total_revenue,
gross_profit, total_assets, current/total liabilities, long_term_debt, shares,
operating_cash_flow) · analist kapsama yalnız ~50-80 sembol · **temiz tarihsel
yabancı-oran serisi yok** (cari değer var, gerçek tarihçe ertelendi) · banka/sigorta
skorlaması kısmen kapalı (PIT veri boşlukları).

---

## 1. Faktör Zoo'su — kanıtlanmış faktörler ve motorla konum

### 1.1 Momentum (12-1, Jegadeesh-Titman)
- **Kanıt:** Cross-section'da en sağlam anomalilerden; BIST dahil EM'de güçlü
  ([Asness-Moskowitz-Pedersen 2013, "Value and Momentum Everywhere"](https://onlinelibrary.wiley.com/doi/10.1111/jofi.12021);
  [Gokcen 2023, BIST](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4588551)).
- **Bizde:** **VAR** — çekirdek faktör, üstelik tek cross-sectional rank uygulayan faktör.
- **BIST-fizibilite:** Yüksek. Zaten çalışıyor; fiyat-only, look-ahead güvenli.

### 1.2 52-Hafta Zirvesi (George-Hwang)
- **Kanıt:** Zirveye yakınlık geçmiş getiriden daha güçlü bir cross-section tahmincisi;
  anchoring kaynaklı ([George-Hwang 2004](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1104491)).
- **Bizde:** **VAR** (`fifty_two_week`), ama **mutlak eşik + sert kapı** ile — orijinal
  bulgu *cross-sectional sıralama* (en yüksek PTH vs en düşük). Kapı geçmeyen tüm
  hisseler None → faktör çoğu rebalansta çok az hisseye ateşliyor olabilir.
- **BIST-fizibilite:** Yüksek. Cross-sectional'a çevirmek düşük riskli (Hipotez H2).

### 1.3 Residüel / İdiyosenkratik-vol-düzeltmeli momentum
- **Kanıt:** Residüel momentum standart momentumun ~yarı volatilitesiyle benzer getiri;
  ayrı ve fiyatlanan bir anomali ([Blitz-Huij-Martens; idiosyncratic momentum
  literatürü](https://www.sciencedirect.com/science/article/abs/pii/S1059056020300927)).
  Vol-ölçekli momentum çöküşleri (crash) azaltır ([Barroso-Santa-Clara 2015;
  Daniel-Moskowitz "Momentum Crashes"](https://www.nber.org/system/files/working_papers/w20439/w20439.pdf)).
- **Bizde:** **KISMEN** — `low_risk_momentum` (vol-adjusted + R² + sığ düşüş) GÖZLEMDE,
  skorlamaya girmiyor. Faz 3'te eklenmesi denendi, OOS'ta default'u yenemedi.
- **BIST-fizibilite:** Orta-yüksek. Fiyat-only, PIT-güvenli. İdiyosenkratik ayrıştırma
  (CAPM/piyasa residüeli) hesaplaması basit ve ucuz (Hipotez H6).

### 1.4 Düşük volatilite / Betting-Against-Beta (BAB)
- **Kanıt:** Düşük-beta/düşük-vol hisseler risk-ayarlı olarak yener; kaldıraç-kısıtı
  açıklaması ([Frazzini-Pedersen 2014, BAB](https://pages.stern.nyu.edu/~lpederse/papers/BettingAgainstBeta.pdf);
  [Blitz-van Vliet 2007, "Volatility Effect"](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=980865)).
  EM'de de vol-sıralı portföyler abnormal getiri ([Blitz et al., EM volatility](https://www.sciencedirect.com/science/article/abs/pii/S1566014113000150)).
- **Bizde:** **KISMEN** — `vol_filter` low-vol *anomaliyi* ölçer ama yalnız stop/hedef +
  high-vol veto için; düşük-vol bir *scoring faktörü* yok. BAB (beta-sıralı) hiç yok.
- **BIST-fizibilite:** Yüksek (fiyat-only). Momentum'la negatif/zayıf korelasyon →
  diversifiye edici (Hipotez H5). BAB long-only versiyonu (düşük-beta tercih) uygundur.

### 1.5 Değer (Book-to-Market, Earnings-Yield)
- **Kanıt:** Fama-French çekirdeği ([Fama-French 1993/2015](https://tevgeniou.github.io/EquityRiskFactors/bibliography/FiveFactor.pdf)).
  **BIST'te en güçlü ve en sağlam faktör** — değer, full sample'da büyümeyi ~%19/yıl
  geçer ([Gokcen 2023](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4588551));
  Borsa İstanbul'da book-to-market etkisi anlamlı ([Emerald, Benchmarking asset pricing
  models, Borsa Istanbul](https://emerald.com/insight/content/doi/10.1108/jes-07-2023-0357/full/html)).
- **Bizde:** **KISMEN** — earnings-yield yalnız `quality_value_momentum` içinde, GÖZLEMDE.
  Saf değer (E/P, B/P) bir scoring faktörü **değil**.
- **BIST-fizibilite:** **YÜKSEK ve yüksek beklenen değer.** E/P = net_income/market_cap
  ve B/P = (total_assets − total_liabilities)/market_cap MaliTablo'dan PIT hesaplanabilir.
  **En güçlü tek eklenti adayı** (Hipotez H1). Momentum'la negatif korelasyon (1.10) →
  birleşim çöküş riskini düşürür.

### 1.6 Karlılık / Kalite (Gross Profitability, ROA, QMJ)
- **Kanıt:** Gross profits-to-assets, B/M kadar güçlü cross-section tahmincisi; net gelir
  R&D/reklam ile bastırıldığından **gross** tercih edilir ([Novy-Marx 2013, "The Other
  Side of Value"](https://www.sciencedirect.com/science/article/abs/pii/S0304405X13000044)).
  QMJ: karlılık+büyüme+güvenlik 24 ülkede risk-ayarlı getiri
  ([Asness-Frazzini-Pedersen, QMJ](https://www.aqr.com/Insights/Research/Working-Paper/Quality-Minus-Junk)).
  Cash-based operating profitability accruals'ı sübsüme eder
  ([Ball-Gerakos-Linnainmaa-Nikolaev 2016](https://www.sciencedirect.com/science/article/abs/pii/S0304405X16300307)).
  BIST'te gross profitability abnormal getiri sağlıyor ([Gokcen 2023]; RMW kanıtı
  EM genelinde *karışık* — bazı BIST testlerinde anlamsız).
- **Bizde:** **KISMEN** — Piotroski (9-kriter) ve qvm'deki ROA GÖZLEMDE. Saf gross
  profitability faktörü yok.
- **BIST-fizibilite:** Yüksek. gross_profit ve total_assets mevcut → GP/A PIT hesaplanır.
  Değerle birleştirildiğinde güçlü ("ucuz + karlı" — Novy-Marx) (Hipotez H4).

### 1.7 Yatırım / Aktif Büyümesi (CMA) ve Accruals/Earnings-Quality
- **Kanıt:** Yüksek aktif büyümesi düşük getiri (FF5 CMA); accruals anomalisi: yüksek
  tahakkuk → düşük gelecekteki getiri, piyasa nakit-akışı bileşeninin daha kalıcı
  olduğunu fiyatlamıyor ([Sloan 1996](https://quantpedia.com/strategies/accrual-anomaly)).
  Cash-based profitability accruals'ı kapsar (yukarı).
- **Bizde:** **KISMEN** — Piotroski içinde Δaktif-büyümesi ve nakit>net-gelir (accrual)
  alt-kriterleri var ama izole faktör değil; CMA/accruals scoring'de yok.
- **BIST-fizibilite:** Orta. Aktif büyümesi = ΔTotal Assets (yıl/yıl) kolay; accruals =
  (NI − OCF)/Total Assets hesaplanabilir. EM'de CMA kanıtı zayıf → düşük öncelik.
  Not: accruals anomalisi 2002 sonrası dünya genelinde **zayıfladı**.

### 1.8 Boyut (Size, SMB)
- **Kanıt:** Tarihsel ama zayıflamış; **BIST'te size primi düşük/anlamsız**
  ([Gokcen 2023]; [Doğan 2022, augmented FF6 Borsa Istanbul](https://onlinelibrary.wiley.com/doi/10.1155/2022/3392984)).
- **Bizde:** **YOK** (ve evrenimiz zaten büyük/orta cap'e yakın, ADV20≥50M likidite kapısı var).
- **BIST-fizibilite:** Düşük değer. **Faktör olarak eklenmesi önerilmez**; mikrocap
  primi BIST'te likidite/işlem-maliyeti ile yenir. Size daha çok **nötralizasyon** ekseni
  olarak kullanılmalı (bkz. §3).

### 1.9 Kısa-vade reversal (1-ay/1-hafta)
- **Kanıt:** 1-ay losers > winners ~%2/ay ham; ama **işlem maliyeti ve likidite-sağlama**
  primi büyük kısmını yer ([Jegadeesh 1990; NY Fed "Decomposing Short-Term Reversal"](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr513.pdf)).
- **Bizde:** **KISMEN** — `mean_reversion_rsi` (%2) küçük bir reversal sleeve.
- **BIST-fizibilite:** Düşük-orta. Yüksek turnover + slipaj BIST'te net getiriyi
  yiyebilir; mevcut küçük ağırlık makul. Genişletme önerilmez.

---

## 2. Faktör birleştirme, standardizasyon, nötralizasyon ve ağırlıklama

### 2.1 Birleştirme: "mixed" vs "integrated"
- **Kanıt:** Integrated (önce tek kompozit skor, sonra seç) genelde mixed'i (her faktöre
  ayrı tek-faktör portföy) geçer; daha yüksek faktör maruziyeti ve backtest getirisi
  ([Robeco, Mixed vs Integrated](https://www.robeco.com/en-int/insights/2017/10/mixed-versus-integrated-multi-factor-portfolios);
  [Research Affiliates, Integrating vs Mixing](https://www.researchaffiliates.com/publications/articles/673-food-for-thought-integrating-vs-mixing);
  [GSAM](https://www.gsam.com/content/dam/gsam/pdfs/us/en/fund-resources/investment-education/look-under-the-hood-multi-factor-strategies.pdf)).
- **Bizde:** **VAR (integrated)** — `missing_as_zero` tek kompozit skor üretip seçiyor.
  Mimari doğru tarafta. (Tek nüans: `missing_as_zero` paydası, eksik faktörü cezalandırır
  → eksik-veri hisseler bastırılır; bu, integrated'in bilinçli bir varyantı.)

### 2.2 Cross-sectional standardizasyon (z-score / rank / winsorization)
- **Kanıt:** Faktörleri birleştirmeden önce **her tarihte cross-sectional z-score veya
  rank** + **winsorize** standardır; farklı ölçekli sinyalleri karşılaştırılabilir kılar,
  aykırıları bastırır ([MSCI Quality Index Methodology — winsorize→z-score](https://www.msci.com/eqb/methodology/meth_docs/MSCI_Quality_Indexes_Methodology_June_2014.pdf);
  [Quantdare, scaling/normalisation](https://quantdare.com/scaling-normalisation-standardisation-a-pervasive-question/)).
- **Bizde:** **EKSİK/tutarsız** — yalnız `momentum_12_1` cross-sectional rank'a çevriliyor.
  Diğer 7 faktör **mutlak `score_high` haritaları** (sabit lo/hi eşikleri). Bu, BIST-TRY
  nominalinde ve rejim kaymalarında faktörlerin karşılaştırılabilirliğini bozar ve sert
  kapılar yüzünden bir faktör çoğu zaman ya 0'a yakın ya da None olur.
- **BIST-fizibilite:** **YÜKSEK ve yüksek beklenen değer.** Tüm scoring faktörlerini
  her rebalansta cross-sectional rank/z-score'a (winsorize'lı) çevirmek mimariye uyar
  (frame zaten cross-sectional çalışıyor) ve look-ahead güvenli. **En yüksek "yapısal"
  iyileştirme adayı** (Hipotez H3).

### 2.3 Nötralizasyon (sektör / boyut / beta)
- **Kanıt:** Cross-sectional faktör skorlarını **sektöre (ve boyuta/betaya) göre
  nötralize etmek** (gruplar içinde z-score veya regresyon residüeli) istenmeyen
  endüstri/boyut bahislerini ayıklar; profesyonel multifaktör inşasının standardı
  ([MSCI Quality Index Methodology — sektör-içi z-score]; faktör-nötralizasyon pratiği).
- **Bizde:** **KISMEN/sadece portföy seviyesinde** — skor seviyesinde nötralizasyon yok;
  yalnız seçimde `select_sector_aware` ile sektör-cap (kaba bir kontrol). Momentum/52w
  doğal olarak güncel kazanan sektörlere yığılır.
- **BIST-fizibilite:** Orta-yüksek. **Sektör-nötr momentum** (sektör-içi rank) BIST'te
  rotasyon gürültüsünü azaltabilir; ama ~259 hissede bazı sektörlerde N çok küçük →
  dikkatli (min sektör boyutu eşiği). Beta-nötralizasyon XU100'e karşı kolay (Hipotez H8).

### 2.4 Ağırlıklama: eşit vs IC/IR-ağırlıklı vs risk-parity vs ML stacking
- **Kanıt:**
  - **Eşit-ağırlık** çoğu durumda OOS'ta zor yenilir; az parametre = az overfit.
  - **IC/IR-ağırlık** (faktör ağırlığı ~ geçmiş information coefficient/ratio) teoride
    optimal ama IC tahmini gürültülü → kısa örnekte overfit riski.
  - **Risk-parity / equal-risk-contribution** faktör ağırlıkları: EW'yi sıkça geçer,
    bear dönemlerde daha iyi ([Indexology, EW vs ERC](https://www.indexologyblog.com/2018/08/22/equal-weight-versus-equal-risk-contribution-strategies-performance-comparison/);
    [Factor Risk Parity, ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S1057521919301371)).
  - **ML stacking** güçlü ama finansta küçük örnek + non-stationarity → yüksek overfit;
    purged CV şart ([López de Prado, "10 reasons ML funds fail"](https://www.garp.org/hubfs/Whitepapers/a1Z1W0000054x6lUAA.pdf)).
- **Bizde:** **EŞİT/literatür-prior + bilinçli serbest-optimize ETMEME.** Faz 2/3 zaten
  serbest ve kısıtlı optimizasyonun OOS'ta default'u yenemediğini gösterdi (44 ay → 8-11
  ağırlık için istatistiksel güç düşük). **Bu doğru karar.**
- **BIST-fizibilite:** IC/IR ve ML ağırlıklama **şu an önerilmez** (örnek çok kısa, overfit).
  Risk-parity faktör ağırlığı parametresiz olduğundan **denenebilir** ama beklenen kazanç
  düşük; öncelik faktör *çeşitlendirme* (yeni eksen) > ağırlık ince-ayar.

---

## 3. Portföy inşası, turnover/decay, rejim, validasyon

### 3.1 Quantile-sort vs score-weighted
- **Kanıt:** Akademik faktör getirileri tipik quantile (decile) long-short; pratik
  long-only fonlar score-weighted veya top-quantile eşit-ağırlık kullanır. Score-weighted
  daha yüksek faktör maruziyeti ama daha yüksek turnover.
- **Bizde:** **VAR (top-N eşit-ağırlık, sektör-cap)** — long-only kişisel tarayıcı için makul.
- **BIST-fizibilite:** Mevcut yaklaşım yeterli. ATR/vol-ölçekli pozisyon boyutu zaten var
  (`_suggest_size`).

### 3.2 Turnover / sinyal decay / half-life kontrolü
- **Kanıt:** Faktör sinyalleri **decay** eder (half-life); aşırı turnover işlem maliyetiyle
  alfayı yer. Turnover-ayarlı IR ve **rebalans bandı / no-trade bölgesi / sinyal yumuşatma**
  standart maliyet-kontrol araçları ([Turnover-Adjusted Information Ratio](https://arxiv.org/pdf/2105.10306)).
- **Bizde:** **EKSİK.** Aylık tam rebalans, top-8'i her ay yeniden kuruyor; turnover ölçülmüyor,
  hold-band/histeresis yok. 10 bps slipaj var ama **turnover sayılmıyor** → backtest
  maliyeti turnover'a duyarsız.
- **BIST-fizibilite:** **YÜKSEK ve yüksek değer.** BIST'te spread/slipaj küçük cap'lerde
  yüksek; turnover ölçümü + histeresis (örn. "sat sadece BUY eşiğinin altına düşerse,
  tut bandı 40→35") net getiriyi korur (Hipotez H7). Önce **turnover'ı raporla**, sonra band.

### 3.3 Rejim-duyarlı tahsis
- **Kanıt:** Momentum çöküşleri panik/yüksek-vol/piyasa-toparlanmasında öngörülebilir;
  vol-ölçekleme ve rejim-koşullu maruziyet Sharpe'ı ~2x'e çıkarabilir ([Daniel-Moskowitz];
  [Barroso-Santa-Clara]).
- **Bizde:** **KISMEN/VAR** — `regime` (BULL/BEAR/PANIC) + veto tavanları + boyut kısması
  (BEAR ×0.7, PANIC ×0.5). Bu, kaba ama doğru yönde rejim-duyarlılık.
- **BIST-fizibilite:** Yüksek. İyileştirme: **vol-hedefleme** (portföy/sinyal volatilitesini
  hedefe ölçekle) ve **rejime göre faktör-ağırlık kayması** (BEAR'da düşük-vol/değer ağırlığı↑).
  Dikkat: rejim-koşullu ağırlık parametre ekler → overfit riski; az ve teorik tut.

### 3.4 Validasyon metodolojisi (overfitting kontrolleri)
- **Kanıt:**
  - **Deflated/Probabilistic Sharpe Ratio:** çoklu-test seçim yanlılığı + non-normallik
    için Sharpe'ı düzeltir; "kaç aday denedik" sayısını cezalandırır
    ([Bailey-López de Prado, Deflated Sharpe](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2460551)).
  - **Probability of Backtest Overfitting (PBO)** ve **Combinatorial Purged CV (CPCV)**:
    overlapping etiketleri **purge** + **embargo** ile temizler, çoklu OOS yolundan
    dağılım üretir ([Bailey et al., PBO](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf);
    [Purged CV](https://en.wikipedia.org/wiki/Purged_cross-validation);
    [López de Prado, Advances in Financial ML]).
  - **Faktör zoo uyarısı:** t-stat > 2 çok gevşek; yeni faktör için ~**t > 3** eşiği
    ([Harvey-Liu-Zhu 2016](https://academic.oup.com/rfs/article-abstract/29/1/5/1843824)).
- **Bizde:** **KISMEN** — train/test + 3-fold WF + ≥0.10 Sharpe marjı **iyi bir temel** ve
  Faz 2/3'te disiplinli uygulandı. Ama: (a) **purge/embargo yok** (faktörler ~14 ay
  lookback ister; train/test sınırında etiket-çakışması sızıntısı olabilir), (b) **Deflated/
  PSR yok** (kaç ağırlık adayı denendiği cezalandırılmıyor — Faz 2/3 binlerce aday tarıyor),
  (c) tek 60/40 split → tek OOS yolu (CPCV dağılımı yok).
- **BIST-fizibilite:** **YÜKSEK ve yüksek değer (düşük maliyet).** Bunlar veri değil
  *metodoloji* eklentisi; mevcut hızlı frame-evaluator üzerine kurulur. **Deflated Sharpe
  + train/test sınırında embargo** ilk adım (Hipotez H9). Bu, gelecekteki tüm faktör/ağırlık
  kararlarını daha güvenilir yapar — "altyapı" yatırımı.

---

## 4. Konumlandırma tablosu (özet)

| # | Yöntem | Aile | Bizde | BIST-fizibilite | Not |
|---|---|---|---|---|---|
| 1.1 | Momentum 12-1 | Momentum | **VAR** | Yüksek | Çekirdek; tek cross-sectional faktör |
| 1.2 | 52-hafta zirvesi | Momentum | VAR (mutlak) | Yüksek | Cross-sectional'a çevrilebilir (H2) |
| 1.3 | Residüel/vol-adj momentum | Momentum | KISMEN (gözlem) | Orta-yüksek | Crash-azaltıcı (H6) |
| 1.4 | Düşük-vol / BAB | Düşük-risk | KISMEN (veto-only) | Yüksek | Diversifiye edici (H5) |
| 1.5 | **Değer (E/P, B/P)** | Değer | KISMEN (gözlem) | **Yüksek** | **BIST'te en güçlü faktör (H1)** |
| 1.6 | Gross profitability / kalite | Kalite | KISMEN (gözlem) | Yüksek | Değerle birleşince güçlü (H4) |
| 1.7 | Yatırım (CMA) / accruals | Kalite | KISMEN (Piotroski) | Orta | EM'de zayıf; düşük öncelik |
| 1.8 | Boyut (SMB) | Boyut | YOK | Düşük | BIST'te anlamsız; nötralizasyon ekseni |
| 1.9 | Kısa reversal | Reversal | KISMEN (%2) | Düşük-orta | Turnover/slipaj yer; genişletme yok |
| 2.1 | Integrated birleştirme | Yapı | **VAR** | — | Mimari doğru |
| 2.2 | **Cross-sectional z/rank + winsorize** | Yapı | **EKSİK** (1/8) | **Yüksek** | **Yapısal iyileştirme (H3)** |
| 2.3 | Sektör/boyut/beta nötralizasyon | Yapı | KISMEN (portföy) | Orta-yüksek | Sektör-nötr momentum (H8) |
| 2.4 | Ağırlıklama (EW/IC/RP/ML) | Yapı | EW (bilinçli) | IC/ML: düşük | EW doğru; RP denenebilir |
| 3.2 | Turnover/decay/half-life | Maliyet | **EKSİK** | **Yüksek** | Histeresis + turnover ölçümü (H7) |
| 3.3 | Rejim-duyarlı tahsis | Rejim | KISMEN (VAR) | Yüksek | Vol-hedefleme ekle |
| 3.4 | **Deflated/PSR + purge/embargo + CPCV** | Validasyon | **KISMEN** | **Yüksek** | **Altyapı (H9)** |

---

## 5. ÖNCELİKLENDİRİLMİŞ HİPOTEZLER (motor-yükseltme görevine girdi)

Sıralama kriteri: (beklenen alfa katkısı × BIST-fizibilite × veri/look-ahead güvenliği) /
(overfit + uygulama riski). **Adopsiyon kuralı her hipotez için aynı:** Faz 2/3
protokolünde TEST (OOS) Sharpe'ında üretim default'unu **≥ 0.10 marjla** geçmedikçe
üretime alınmaz; aksi hâlde GÖZLEMDE kalır.

> Veri arka planı: §0'daki MaliTablo alanları (net_income, gross_profit, total_assets,
> total_liabilities, shares, operating_cash_flow) **PIT** (`release_date<=t`) — yani
> değer/kalite faktörleri look-ahead güvenli üretilebilir. **Analist ve yabancı-oran
> tarihsel olarak PIT-güvenli DEĞİL → backtest/scoring'e SOKULMAZ (gözlemde kalır).**

---

### H1 — Değer faktörünü (E/P + B/P) SKORLAMAYA aday et **[EN YÜKSEK ÖNCELİK]**
- **Tam değişiklik:** Yeni `value_composite` faktörü: cross-sectional rank(E/P) ve
  rank(B/P) ortalaması. E/P = NI / market_cap, B/P = (total_assets − total_liabilities)
  / market_cap, **PIT** (`release_date<=t`). Banka/sigorta hariç (mevcut EXCLUDED deseni).
  Önce gözleme ekle, sonra `calibrate-extended` ile 8→9 faktör OOS testi.
- **Beklenen etki:** Momentum'la **negatif korelasyon** (−0.5/−0.6) → çöküş-direnci +
  Sharpe artışı; BIST'te değer **en güçlü faktör** olduğundan en yüksek beklenen alfa.
- **OOS validasyon:** `precompute_frames_extended` mantığıyla 9-faktör frame; train/test +
  WF; default 8f'i ≥0.10 Sharpe geçmeli. Ayrıca tek-başına faktörün IC'sini (Spearman,
  skor vs ileri-getiri) raporla; t > 3 ara (Harvey-Liu-Zhu).
- **Veri/look-ahead riski:** **Düşük.** MaliTablo PIT mevcut. Erken dönem (2022-23)
  fundamentals seyrek (REPORT-PHASE3 uyarısı) → değer skoru o pencerede None; bunu
  `missing_as_zero` doğru cezalandırır. Negatif-özsermaye/negatif-NI uç durumları için
  rank kullan (mutlak oran değil), winsorize.
- **SONUÇ (Faz 4'te UYGULANDI + OOS test edildi):** `value_composite` (E/P+B/P, kesitsel
  avg-rank, PIT, banka/sigorta hariç) **gözlem faktörü olarak eklendi** (`calibrate-value`
  CLI, deney `9factor_value`, `calibration_runs`). OOS sonucu: en iyi 9-faktör varyantı
  TEST Sharpe **2.49 vs 8-faktör default 2.45 → +0.04 < 0.10 marj → BENİMSENMEDİ, gözlemde
  kaldı.** Faktör IC'si **+0.046 (t=1.37)** — yönü doğru (ucuz hisseler hafif üstün, gürültü
  faktöründen ayrışıyor) ama 44-aylık örneklemde zayıf (Harvey-Liu-Zhu t>3 eşiğinin çok
  altında). Brifing beklentisi doğrulandı: değer en iyi aday ama örneklem terfi için yetersiz.
  **Yan kazanç:** value/qvm için gereken `shares` alanını İşY-tercihli sembol-düzeyi birleştirme
  düşürüyordu → field-level `_merge_funds` düzeltmesiyle canlı kapsam **6→234/261** (qvm de
  düzeldi). Daha çok veri birikince (veya H3 standardizasyonuyla) yeniden sınanabilir.

### H2 — Tüm momentum/teknik faktörleri cross-sectional rank'a çevir **[YÜKSEK]**
*(H3'ün momentum'a özel alt-kümesi; ayrı test edilebilir)*
- **Tam değişiklik:** `fifty_two_week`, `trend_leaders`, `sector_rotation_short`,
  `momentum_acceleration`, `short_momentum_3_1`, `relative_breakout` için mutlak
  `score_high` çıktısını her rebalansta **cross-sectional percentile rank** ile değiştir
  (momentum_12_1'de zaten yapıldığı gibi; runner Faz 2 ve calibration frame'leri buna hazır).
  Sert kapılar None üretmeye devam edebilir; rank yalnız ateşleyen hisseler arasında.
- **Beklenen etki:** Faktörler arası karşılaştırılabilirlik; TRY-nominal/rejim kaymalarına
  dayanıklılık; mutlak eşiklerin sömürdüğü gürültü azalır → daha stabil combined skor.
- **OOS validasyon:** Aynı protokol; rank-versiyon vs mutlak-versiyon TEST Sharpe + turnover.
- **Veri/look-ahead riski:** **Çok düşük** (fiyat-only, cross-sectional `at` anında).

### H3 — Standardizasyon katmanı: winsorize + cross-sectional z-score, tüm faktörlere **[YÜKSEK, YAPISAL]**
- **Tam değişiklik:** Combine'dan önce ortak bir adım: her faktör skorunu her tarihte
  [1,99] persentilde winsorize et, sonra cross-sectional z-score (veya rank-to-uniform).
  `missing_as_zero` paydası ve None-cezası korunur (z-score yerine "eksik=ortalama=0"
  kararına dikkat — *None hâlâ paya 0, paydaya ağırlık* invariantı bozulmamalı; bu yüzden
  rank-to-[0,100] tercih edilebilir, z-score'da 0-merkezleme combined ölçeğini ve 50/40/30
  etiketlerini bozar → **etiketler yeniden kalibre edilmeli**).
- **Beklenen etki:** Aykırı-dayanıklılık + faktör karşılaştırılabilirliği (MSCI/endüstri
  standardı). H2'yi de kapsar.
- **OOS validasyon:** Aynı protokol. **Kritik:** combiner ölçeği değişirse `labels.py`
  eşikleri (50/40/30) ve veto tavanı (49.99) yeniden kalibre + 20+ test güncellenmeli.
- **Veri/look-ahead riski:** Düşük (fiyat/PIT-fundamentals). **Uygulama riski orta**
  (etiket/veto kalibrasyonu zinciri — CLAUDE.md "labels'ı doğrulamadan değiştirme").

### H4 — Gross-profitability kalite faktörü (değerle birlikte) **[ORTA-YÜKSEK]**
- **Tam değişiklik:** `quality_gp` = cross-sectional rank(gross_profit / total_assets),
  PIT, banka/sigorta hariç. Tek başına VE H1 ile birlikte 8→9/10 faktör test et.
- **Beklenen etki:** "Ucuz + karlı" (Novy-Marx) → değer faktörünün value-trap'lerini
  filtreler; QMJ benzeri kalite primi.
- **OOS validasyon:** Aynı protokol; H1 ile etkileşim (birlikte mi tek mi daha iyi?).
- **Veri/look-ahead riski:** Düşük (gross_profit + total_assets PIT mevcut). BIST'te RMW
  kanıtı *karışık* → tek başına marjı geçmeyebilir; değerle kombinasyonu daha umutlu.

### H5 — Düşük-volatilite / düşük-beta faktörünü skorlamaya aday et **[ORTA-YÜKSEK]**
- **Tam değişiklik:** `low_vol` = cross-sectional rank(−realized_vol) veya rank(−beta_XU100).
  `vol_filter` zaten ham vol'ü hesaplıyor; bunu *scoring* faktörüne terfi adayı yap (gözlemde
  başla). Long-only "düşük-beta tercihi" formu (BAB'ın long bacağı).
- **Beklenen etki:** Momentum'la zayıf/negatif korelasyon → diversifikasyon; bear/panik
  dayanıklılığı. BIST EM'de vol-etkisi mevcut.
- **OOS validasyon:** Aynı protokol; rejim-bazlı (BEAR/PANIC bloklarında katkı belirgin mi?).
- **Veri/look-ahead riski:** Çok düşük (fiyat-only). Risk: momentum-ağırlıklı bir motorda
  düşük-vol ağırlığı çekirdek momentum'u seyreltebilir (Faz 3'teki `missing_as_zero`
  seyreltme dersi) → küçük ağırlıkla başla.

### H6 — İdiyosenkratik/residüel momentum (standart momentum yerine veya yanında) **[ORTA]**
- **Tam değişiklik:** momentum_12_1'i, XU100'e (ve istenirse sektör endeksine) karşı 36-ay
  regresyon **residüellerinin** 12-1 birikimi ile değiştir/tamamla; sonra cross-sectional rank.
- **Beklenen etki:** ~yarı volatilite, benzer getiri, **daha az momentum-crash** → daha
  yüksek Sharpe (Blitz; Daniel-Moskowitz).
- **OOS validasyon:** standart-mom vs residüel-mom A/B; TEST Sharpe + max drawdown + crash
  ayları.
- **Veri/look-ahead riski:** Düşük (fiyat-only). Risk: 36-ay regresyon lookback'i evren
  geçmişini kısaltır (zaten ~14 ay isteniyor); erken backtest penceresi daralır.

### H7 — Turnover ölçümü + histeresis (no-trade bandı) **[ORTA, MALİYET-KORUMA]**
- **Tam değişiklik:** (a) Backtest'e **turnover metriği** ekle (rebalanslar arası isim
  değişim oranı) ve maliyeti turnover'a bağla. (b) **Histeresis:** mevcut pozisyonu
  satmak için combined skorun BUY eşiğinin *belirgin altına* (örn. 35) düşmesini iste
  (tut-bandı), böylece eşik etrafında gidip-gelmeyi engelle.
- **Beklenen etki:** Net getiri korunur (özellikle BIST'te yüksek-spread isimlerde),
  turnover↓, sinyal-decay'e dayanıklılık.
- **OOS validasyon:** Bant-genişliği grid'i (örn. sat-eşiği ∈ {30,35,40}) TEST net-CAGR
  + turnover; tek bir bandı "kazandı" diye seçme — istikrar ara.
- **Veri/look-ahead riski:** Çok düşük. Risk: band bir hiperparametre → overfit; az sayıda
  teorik değer dene, WF'de stabil olanı al.

### H8 — Sektör-nötr momentum (sektör-içi cross-sectional rank) **[ORTA]**
- **Tam değişiklik:** Momentum/52w rank'ını **tüm evren** yerine **sektör-içinde** hesapla
  (min sektör boyutu eşiğiyle; küçük sektörler evren-geneline düşer). Mevcut sektör-cap
  seçimine ek, *skor seviyesinde* nötralizasyon.
- **Beklenen etki:** Tek-sektör momentum yığılmasını azaltır, sektörler-arası daha dengeli
  alfa; rotasyon gürültüsü↓.
- **OOS validasyon:** Sektör-nötr vs evren-geneli rank TEST Sharpe + sektör-konsantrasyonu.
- **Veri/look-ahead riski:** Düşük. Risk: ~259 hissede bazı sektörlerde N<5 → gürültülü
  rank; eşik şart. BIST'te sektör endeksleri zaten sentetik (kalite kontrolü gerekir).

### H9 — Validasyon altyapısı: Deflated Sharpe + train/test embargo (+ ileride CPCV) **[ORTA, ALTYAPI]**
- **Tam değişiklik:** (a) `calibration.py` karar adımına **Deflated/Probabilistic Sharpe**
  ekle: kaç aday ağırlık/faktör denendiğini (n_trials) ve getiri skew/kurtosis'i hesaba
  katarak seçilen varyantın Sharpe'ını deflate et — adopsiyon kararı DSR > eşik olsun.
  (b) Train/test sınırına **embargo** (faktör lookback'i kadar, ~14 ay → frame bazında
  birkaç ay) koy ki etiket-çakışması sızmasın. (c) İleride: 60/40 yerine **CPCV** ile çoklu
  OOS yolu → PBO tahmini.
- **Beklenen etki:** Daha güvenilir adopsiyon kararları; "binlerce aday taradık" seçim
  yanlılığının cezalandırılması (Faz 2/3'te tam da bu yapılıyor — şu an gözle değerlendiriliyor,
  DSR bunu sayısallaştırır). **Tüm gelecekteki H1-H8 kararlarını sağlamlaştırır.**
- **OOS validasyon:** Kendi-doğrulayan (metodoloji). Bilinen overfit varyant (Faz 3 ext_free)
  üzerinde DSR'nin onu düzgün reddettiğini göster.
- **Veri/look-ahead riski:** Yok (veri değil yöntem). Düşük maliyet, yüksek "araç" değeri.
- **SONUÇ (Faz 4'te UYGULANDI):** (a) Probabilistic + Deflated Sharpe `calibration.py`'ye
  eklendi (kendi-içinde normal CDF/ppf — scipy bağımlılığı yok). Her adopsiyon kararına
  **ikinci kapı**: bir aday ancak OOS marjı **≥0.10 VE** DSR **≥0.90** ise benimsenir.
  (b) train/test sınırına **embargo=1 frame** (1-aylık ileri-getiri çakışması) eklendi.
  **Kanıt (kendi-doğrulama):** 8-faktör kalibrasyonda en iyi aday PSR=**0.98** ama
  DSR=**0.66** — 4457 ağırlık denemesiyle deflate edildi → seçim yanlılığı doğru cezalandı,
  default korundu. H1 değer deneyi DSR≈0.90 sınırında + marj +0.06<0.10 → yine gözlemde
  (verdict rigora dayanıklı). CPCV (çoklu OOS yol) ileriye bırakıldı. Artık tüm faktör/ağırlık
  kararları DSR-kapılı.

---

### Önerilen sıra (motor-yükseltme görevine)
1. **H9** (altyapı — sonraki tüm kararları güvenilir kılar; ucuz).
2. **H1** (değer — en yüksek beklenen alfa, BIST'in en güçlü faktörü, PIT-güvenli).
3. **H3/H2** (standardizasyon — yapısal; H1'in faktör-karşılaştırmasını da düzeltir).
4. **H4 + H5** (kalite + düşük-vol — değer/momentumla diversifiye edici çiftler).
5. **H7** (turnover/histeresis — net-getiri koruması; BIST mikroyapısı için değerli).
6. **H6, H8** (residüel & sektör-nötr momentum — momentum ailesini rafine eder).

> **Sıfır-değişiklik beklentisini de kabul et:** Faz 2/3 dersi — yeni faktör/ağırlık
> çoğu zaman OOS'ta default'u geçemez. Hedef "skoru şişirmek" değil; **istatistiksel
> olarak savunulabilir** bir iyileştirme bulmak veya bulamadığını kanıtlayıp gözlemde
> bırakmaktır. 44 aylık örnek hâlâ 8+ ağırlık için zayıf; **değer/kalite gibi teorik
> önceliği güçlü, BIST'te kanıtlı ve momentum'la negatif-korelasyonlu** eklentiler en
> yüksek "gerçek" şansa sahip.

---

## 6. FAZ 4 — UYGULANAN TESTLERİN SONUCU (çift kapı: marj ≥0.10 VE DSR ≥0.90)

| Hipotez | Durum | OOS Sharpe | DSR | Karar |
|---|---|---:|---:|---|
| H1 değer (E/P+B/P) | uygulandı+test | 2.34 | ~0.90 | gözlemde (marj +0.06<0.10) |
| H9 DSR + embargo | uygulandı | — | — | **altyapı — çift kapı artık aktif** |
| H2 kesitsel rank (8 faktör) | test | **1.60** | 0.98 | gözlemde (default 2.28'in ALTINDA) |
| H3 z-score (8 faktör) | test | **1.29** | 0.96 | gözlemde (default'un altında) |
| H4+H5 gross-prof + düşük-vol | test | **2.20** | 0.67 | gözlemde (default'a yakın ama altında) |

**Kayda değer bulgu:** H2/H3 — 8 faktörü kesitsel rank/z-score'a çevirmek OOS Sharpe'ı
**düşürdü** (1.60 / 1.29 vs default **2.28**). Yani mevcut **mutlak-eşik + sert-kapı**
tasarımı bu 44-aylık örneklemde saf standardizasyondan daha iyi performans verdi —
kapılar/eşikler gerçek sinyal taşıyor. Bu, brifingin "standardizasyon yapısal iyileştirme
olur" prior'ının **tersi**; disiplinli OOS testi prior'ı çürüttü (faktör-mühendisliğinde
sezgi yerine test). H4+H5 default'a yakın ama geçmedi + DSR düşük (binlerce ağırlık
denemesiyle deflate).

**Net: denenen tüm faktör/yapı hipotezleri (H1–H5) OOS'ta 8-faktör default'u GEÇEMEDİ →
üretim DEĞİŞMEDİ; hepsi gözlemde (H1–H5).** Faz 2/3
dersinin tekrarı: 44-aylık örneklem yeni faktör/ağırlık adoptasyonu için istatistiksel olarak
yetersiz. Adoptasyon mekanizması artık DSR-kapılı (H9) — gelecekte daha çok veri birikince
(özellikle değer/kalite) yeniden ve daha güvenilir sınanabilir. CLI: `calibrate-value`,
`calibrate-factors`; `calibration_runs` deneyleri: `9factor_value`, `factor_engineering`.

---

## 7. BRİFİNG TAMAMLANDI — H6/H7/H8 + genel sonuç

| Hipotez | OOS Sharpe (test) | DSR | 3-blok tutarlı? | Karar |
|---|---:|---:|---|---|
| **H6 residüel momentum (ADD)** | **2.62** | **0.975** (4457-deneme deflate) | **EVET (3/3 blok)** | ✅ GEÇTİ → **BENİMSENDİ** |
| H6 residüel momentum (SWAP) | 2.95 | 0.9999 | 2/3 blok (blok1 ~başabaş) | ✅ geçti (daha değişken) |
| H8 sektör-nötr momentum | 1.93 | 0.99 | — | ❌ default altında |
| H7 turnover / histeresis | band-yok 2.07 (turnover %48) → band-35 1.94 (%42) | — | — | ❌ band Sharpe'ı düşürüyor |

**Residüel momentum, TÜM kampanyanın OOS+DSR çift kapısını geçen TEK hipotezi.** Look-ahead-güvenli
(benchmark `≤at` dilimli — kod doğrulandı), literatür-destekli (Blitz-Huij-Martens; momentum-crash
azaltma), **3 zaman-bloğunun hepsinde** default'u geçiyor (ADD: 1.70/0.99/2.73 vs 1.60/0.79/2.40;
tam-dönem 1.65 vs 1.49, +0.16). DSR 4457 ağırlık denemesine karşı deflate edilip hâlâ geçiyor →
seçim yanlılığına dayanıklı. **H7 turnover ölçümü (yan kazanç):** üretim ~**%48 aylık turnover**;
no-trade bandı %42'ye indiriyor ama net Sharpe düşüyor → benimsenmedi.

**Karar:** residüel momentum **scoring'e BENİMSENDİ** (kullanıcı onayı + tam-backtest doğrulamasıyla).
Production artık **9-faktör** (residüel %3 ham ağırlık, kesitsel-rank; combiner Σ=1.03'e normalize).
Tam 3yr standart backtest: **%73.8→%83.3 CAGR · 1.90→2.11 Sharpe · −%20.6→−%17.2 maks-düşüş ·
win-rate %69→%75**, etiketler sağlam (max combined ~72, recalibrasyon gerekmedi). **Kampanya net
çıktısı: 9 yapı/faktör hipotezinden yalnız residüel momentum çift kapıyı geçti ve benimsendi;
diğer 8'i gözlemde.** Artık **9 scoring + 11 gözlem** faktörü. CLI `calibrate-briefing`;
`calibration_runs` experiment=`briefing_rest`.

---

## Kaynakça (seçme)

**Faktörler.** Fama-French 5-faktör: <https://tevgeniou.github.io/EquityRiskFactors/bibliography/FiveFactor.pdf> ·
Jegadeesh-Titman / Value-Momentum Everywhere (Asness-Moskowitz-Pedersen 2013): <https://onlinelibrary.wiley.com/doi/10.1111/jofi.12021> ·
George-Hwang 52-week high: <https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1104491> ·
Novy-Marx gross profitability: <https://www.sciencedirect.com/science/article/abs/pii/S0304405X13000044> ·
QMJ (Asness-Frazzini-Pedersen): <https://www.aqr.com/Insights/Research/Working-Paper/Quality-Minus-Junk> ·
BAB (Frazzini-Pedersen 2014): <https://pages.stern.nyu.edu/~lpederse/papers/BettingAgainstBeta.pdf> ·
Blitz-van Vliet volatility effect: <https://papers.ssrn.com/sol3/papers.cfm?abstract_id=980865> ·
İdiyosenkratik momentum: <https://www.sciencedirect.com/science/article/abs/pii/S1059056020300927> ·
Sloan accruals: <https://quantpedia.com/strategies/accrual-anomaly> ·
Cash-based profitability subsumes accruals (Ball et al. 2016): <https://www.sciencedirect.com/science/article/abs/pii/S0304405X16300307> ·
Kısa reversal (Jegadeesh 1990 / NY Fed): <https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr513.pdf>

**BIST / EM kanıtı.** Gokcen 2023, "Factor Investing in the Turkish Equity Market": <https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4588551> ·
Benchmarking asset pricing models, Borsa Istanbul (Emerald/JES): <https://emerald.com/insight/content/doi/10.1108/jes-07-2023-0357/full/html> ·
Doğan 2022, augmented FF6 + momentum, Borsa Istanbul: <https://onlinelibrary.wiley.com/doi/10.1155/2022/3392984> ·
EM volatility effect (Blitz et al.): <https://www.sciencedirect.com/science/article/abs/pii/S1566014113000150>

**Birleştirme / standardizasyon / nötralizasyon / ağırlıklama.** Robeco mixed-vs-integrated: <https://www.robeco.com/en-int/insights/2017/10/mixed-versus-integrated-multi-factor-portfolios> ·
Research Affiliates integrating-vs-mixing: <https://www.researchaffiliates.com/publications/articles/673-food-for-thought-integrating-vs-mixing> ·
GSAM multi-factor under the hood: <https://www.gsam.com/content/dam/gsam/pdfs/us/en/fund-resources/investment-education/look-under-the-hood-multi-factor-strategies.pdf> ·
MSCI Quality Index (winsorize→z-score, sektör-içi): <https://www.msci.com/eqb/methodology/meth_docs/MSCI_Quality_Indexes_Methodology_June_2014.pdf> ·
EW vs equal-risk-contribution (Indexology): <https://www.indexologyblog.com/2018/08/22/equal-weight-versus-equal-risk-contribution-strategies-performance-comparison/> ·
Factor risk parity (ScienceDirect): <https://www.sciencedirect.com/science/article/abs/pii/S1057521919301371>

**Maliyet / rejim.** Momentum crashes (Daniel-Moskowitz): <https://www.nber.org/system/files/working_papers/w20439/w20439.pdf> ·
Turnover-adjusted IR: <https://arxiv.org/pdf/2105.10306>

**Validasyon / overfitting.** Deflated Sharpe (Bailey-López de Prado): <https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2460551> ·
Probability of backtest overfitting: <https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf> ·
Purged / Combinatorial Purged CV: <https://en.wikipedia.org/wiki/Purged_cross-validation> ·
Harvey-Liu-Zhu, factor zoo / t>3: <https://academic.oup.com/rfs/article-abstract/29/1/5/1843824> ·
López de Prado, "10 reasons ML funds fail": <https://www.garp.org/hubfs/Whitepapers/a1Z1W0000054x6lUAA.pdf>
