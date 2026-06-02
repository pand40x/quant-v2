# REPORT — Determinizm Denetimi (Faz 4)

**Soru:** BIST evreninde algoritma + backtest motorunda determinizmin skora/sıralamaya/etikete etkisi nedir?

**Sonuç (verdict):** **Motor deterministiktir.** Aynı girdiyle canlı pipeline 3 kez
çalıştırıldığında birleşik skorlar, sıralama ve etiketler **bit-aynı** çıktı (261 sembol,
`at = 2026-06-02`). CLAUDE.md invariant'ları (özellikle #6 `(value, symbol)` tie-break ve
#4 veto tavanı 49.99) hem kodda hem pratikte tutuyor. Determinizmi bozan **zorunlu** bir
düzeltme yok; 2 küçük güvenlik sıkılaştırması uygulandı, 1 görsel tutarsızlık belgelendi
(uygulanmadı — invariant riski).

---

## 1. Yöntem

- **Ampirik:** canlı sinyal hesabı sabit bir `at` için 3 kez koşturuldu; parmak izi =
  (rank, symbol, combined_score, label, tüm algo skorları, features). `run1==run2==run3`.
- **Statik:** skorlama/combiner/sıralama/etiket/backtest yolları satır satır tarandı
  (`strategy/combiners.py`, `pipeline/runner.py`, `pipeline/selection.py`, `backtest/engine.py`,
  `backtest/calibration.py`, `algorithms/*`, `*/repository.py`).
- **Saf-fonksiyon probu:** `combine_missing_as_zero` ve sıralama (`np.lexsort` vs `sorted`)
  anahtar/sıra permütasyonlarına karşı test edildi.

**Knife-edge bulguları:** `ULUSE = 49.99 → BUY` (veto tavanı tam STRONG_BUY'un 0.01 altında →
invariant #4 çalışıyor), `KUTPO = 30.01 → HOLD`. Her koşuda aynı.

---

## 2. Kaynak-bazlı şiddet tablosu

| Kaynak | Konum | Skor/rank/etiketi bozar mı? | Şiddet |
|---|---|---|---|
| Combiner float toplama sırası | `strategy/combiners.py:17` | Hayır — `weights.items()` sabit sıra | Yok |
| Momentum kesitsel rank tie | `pipeline/runner.py` | Hayır — `(value, symbol)` ikincil anahtar | Yok |
| Final sıralama tie | `pipeline/runner.py` `(-combined, symbol)` | Hayır | Yok |
| Sektör-duyarlı seçim (canlı/API) | `pipeline/selection.py`, `api/routes.py` | Hayır — girdi zaten sıralı, yeniden sıralanır | Yok |
| Veto tavanı float `49.99<50` | `runner.py`, `config.py` | Hayır — sabit literal; `round(min(x,49.99),2)=49.99` | Yok |
| Kalibrasyon veto/lexsort/`np.unique` | `backtest/calibration.py` | Hayır — vektörel; lexsort ≡ python sort | Yok |
| `_rebalance_dates` groupby/min | `backtest/engine.py` | Hayır — Period-index sıralı, çıktı artan | Yok |
| Repo view'ları tek-alan `-fiscal_year` sort | `fundamentals/`, `isyatirim/repository.py` | Hayır — `(symbol, fiscal_year)` unique index | Yok |
| `load_foreign_map` `-date` first-wins | `isyatirim/repository.py` | Hayır — `(symbol, date)` unique | Yok |
| `load_dilution_map` `-event_date` first-wins | `isyatirim/repository.py` | Pratikte hayır; teorik aynı-tarih/farklı-`kind` ucu | Çok düşük → **düzeltildi** |
| `load_bank_ratios_map` max-by-period | `universe/repository.py` | Hayır — açık `r.period > cur.period` | Yok |
| yfinance/İşY ingest satır sırası | `market_data/yfinance_source.py`, `isyatirim/ingest.py` | Hayır — `load_series` yeniden sıralar; idempotent upsert | Yok |
| `write_signals` `ordered=False` | `signals/repository.py` | Hayır — bağımsız keyed upsert | Yok |
| RNG / seed | `calibration.py` (`optimize`) | Hayır — yalnız kalibrasyonda, sabit seed; canlı/backtest skorda RNG yok | Yok |
| asyncio / paralellik | tüm `await` | Hayır — gerçek eşzamanlılık yok, tek-thread numpy | Yok |
| NaN/None eleme sırası | `algorithms/*`, `indicators.py` | Hayır — `.dropna()` index-sıralı; `is not None` kapıları; None≠0 korunur | Yok |
| Evren değişimi (TRALT/KOZAL) | `universe/seed.py`, `resolve.py` | Veri katmanı, kod değil — beklenen; `resolve_universe` `sorted()` döner | Kapsam dışı |
| Canlı (py-loop) vs kalibrasyon (numpy) combined | `runner.py` vs `calibration.py` | Hayır (motor-içi). Motorlar-arası ~7e-15 ULP, `round(_,2)` sonrası kaybolur | Çok düşük |
| **Etiket: yuvarlanmamış vs saklanan yuvarlı skor** | `runner.py` | Deterministik ama görsel tutarsızlık (bkz. §4 Fix-1) | **Düşük** |
| `signals_for_date` Mongo `.sort` ikincil anahtar yok | `signals/repository.py` | Düşük — yalnız `scanner` tablo satır sırası; pick'ler etkilenmez | Düşük → **düzeltildi** |

**Özet:** combiner anahtar-sırası testi (saf fonksiyon), `lexsort ≡ sorted` testi ve
3× ampirik koşu hepsi determinizmi doğruladı. Bozan bir kaynak bulunmadı.

---

## 3. Uygulanan düzeltmeler (güvenli sıkılaştırma)

İkisi de invariant-nötr, yalnız belirsiz tie sıralarını sabitler:

1. **`signals/repository.py` — `signals_for_date`**: `sort("combined_score", -1)` →
   `sort([("combined_score", -1), ("symbol", 1)])`. `scanner` tablosunda eşit skorlu
   satırların sırası artık sabit. Pick'ler `routes.py`'de zaten yeniden sıralandığı için
   etkilenmez.
2. **`isyatirim/repository.py` — `load_dilution_map`**: `sort("-event_date")` →
   `sort("-event_date", "+kind")`. Aynı sembol+tarih, farklı `kind` durumunda seçim
   deterministik. Yalnız `dilution_flag` gözlem faktörünü etkiler (combined'a girmez).

**Regresyon testi:** `backend/tests/test_determinism.py`
- `test_pipeline_bit_identical_under_input_permutation` — 4 sembol (ikisi **birebir aynı
  fiyat serisi** → zorunlu kesitsel tie), tüm girdi permütasyonlarında skor+etiket+rank
  bit-aynı olmalı. `(value, symbol)` tie-break'i doğrudan sınar.
- `test_combiner_invariant_to_key_order` — `missing_as_zero` ağırlıklı ortalamadır; anahtar
  sırası sonucu ~1e-9 toleransında değiştirmez.

---

## 4. Uygulanmayan, belgelenen bulgu — Fix-1 (etiket yuvarlama tutarsızlığı)

`pipeline/runner.py` etiketi **yuvarlanmamış** `combined` üzerinden üretir ama
`combined_score`'u `round(combined, 2)` olarak saklar. Knife-edge'de (ör. 49.996) etiket
doğru biçimde BUY (<50) olur ama saklanan skor **50.00** görünür → UI'da çelişkili
"50.00 / BUY". **Pick listesi yine doğru** (BUY alınabilir); yalnız nadir bir görsel
tutarsızlık.

**Neden uygulanmadı:** etiketi yuvarlı değere taşımak knife-edge'de eşik davranışını
oynatır ve **backtest pick'leri etiketle seçtiği için** sonuçları kaydırabilir (invariant
#3 "eşikleri doğrulamadan değiştirme"). Faz 4 motor çalışmasında backtest CAGR'ın
değişmediği kanıtlanırsa benimsenebilir; şimdilik nadir + görsel olduğu için belgelenip
bırakıldı.

**Önerilen (gelecekte, backtest-invariant doğrulamasıyla):**
`label = score_to_label(ss.combined_score)  # yuvarlı değer üzerinden`

---

## 5. Nihai değerlendirme

Determinizmin skora etkisi **pratikte sıfır**: motor aynı girdi için aynı çıktıyı üretir.
Tek gerçek (düşük) bulgu görsel bir yuvarlama tutarsızlığıdır ve pick'leri etkilemez.
İki güvenli tie-break sıkılaştırması + bir regresyon testi eklendi. Determinizm artık
otomatik testle korunuyor.
