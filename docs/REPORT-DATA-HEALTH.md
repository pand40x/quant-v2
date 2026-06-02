# REPORT — Veri Sağlığı Modülü (Faz 4)

Tasarım: `docs/PLAN-DATA-HEALTH.md`. Bu rapor **uygulanan** modülü ve canlı veriye
karşı ilk sağlık görüntüsünü özetler.

## Ne inşa edildi

Modüler-monolith disiplinine uyan, salt-okunur, tam entegre bir **Veri Sağlığı**
modülü: algoritma + backtest motorunu besleyen **12 kaynağın** her birinin varlığı,
kapsamı, tazeliği, şema/aralık geçerliliği, PIT tutarlılığı ve cron-koşu durumu tek
bakışta yeşil/sarı/kırmızı.

```
backend/app/modules/data_health/
  models/registry.py   — SourceSpec + 12-kaynak REGISTRY (feeds = strateji algo id'leri, drift-guard)
  models/report.py     — Status/Finding/SourceHealth/HealthReport (saf tipler)
  checks.py            — 9 SAF check (existence, coverage, freshness, schema_range,
                          pit_present, pit_sanity, cross_validation, job_run, missing_factor) + rollup'lar
  repository.py        — TÜM Mongo okuması (ucuz count/distinct/max-date + $or/$expr aralık sayımı; defensive job_runs)
  service.py           — probe → checks → HealthReport agregasyonu + manifest
backend/app/api/health_routes.py  — GET /api/health/{data, data/{id}, manifest}
frontend/src/pages/DataHealthPage.tsx + NavBar "Veri Sağlığı" + /veri-sagligi route
backend/tests/test_data_health.py — 53 DB'siz birim testi (saf check mantığı)
```

**İnvariant uyumu:** Mongo yalnız `repository.py`'de; `checks.py` saf (I/O importu yok);
deterministik (registry sırası sabit); `None ≠ 0` (değerlendirilemeyen check `SKIPPED`,
sahte yeşil değil); look-ahead **üretmez** (yalnız okur). `core/db.py` değişmedi
(sıfır-dokunuş wiring: yalnız router include + 1 frontend route). `job_runs` defensive
okunur — cron modülü (#6) henüz yokken `UNKNOWN`'a düşer, asla çökmez.

## Statü modeli

- Kaynak statüsü = check'lerin en kötüsü. `existence`/`pit_sanity` RED → kaynak doğrudan
  RED (look-ahead ihlali en kritik). Yalnız SKIPPED/UNKNOWN → UNKNOWN (sahte yeşil yok).
- Genel = girdi sağlığı: bir **girdi** RED → genel RED; **çıktı** bayatlığı (signals/
  backtest) en fazla AMBER'a çeker, RED yapmaz (operasyonel uyarı).

## Canlı sağlık görüntüsü (2026-06-02)

**Genel: SORUN (kırmızı)** — yeşil 7 · sarı 2 · kırmızı 3 · evren 261.

| Kaynak | Rol | Durum | Son güncel | Kapsam | Tetikleyen bulgu |
|---|---|---|---|---|---|
| prices | girdi | 🟡 | 02.06 | %100 (287/287) | şema: 35 bozuk bar (%0.01) |
| fundamentals | girdi | 🟢 | 01.05 | %96 (234/245) | — |
| isy_financials | girdi | 🟡 | 16.03 | %98 (239/245) | çapraz-doğrulama: net_income medyan |Δ| %10 |
| analyst | girdi | 🔴 | 02.06 | %28 (68/245) | kapsam %28 (BIST analist kapsaması doğal olarak düşük) |
| foreign | girdi | 🟢 | 02.06 | %95 (249/261) | — |
| capital_events | girdi | 🔴 | 16.12 | %98 (256/261) | şema: 93 satır oran>%1000 (%2.7) |
| bank_ratios | girdi | 🔴 | 16.03 | %100 (10/10) | PIT: available_at %41 null |
| sectors / index_membership | seed | 🟢 | — (statik) | — | freshness SKIPPED |
| signals / backtest_runs / calibration_runs | çıktı | 🟢 | güncel | — | — |

Bunların hepsi **gerçek** veri bulguları (modül bug'ı değil): analist kapsam boşluğu,
sermaye-olayı oran parse uçları, banka PIT null'ları, İşY/yfinance NI sapması, 35 bozuk
fiyat barı. `job_runs` her kaynakta `unknown` (koleksiyon yok → #6 dolduracak).

> **Faz 4 ek bulgusu:** Veri Sağlığı'nın ortaya çıkardığı bu sınıf, motor upgrade'inde
> bulunan **düzeltilmemiş bedelli/split artefaktlarını** (CCOLA 10.8×, KSTUR 26× vb.,
> bkz. REPORT-PHASE4-engine.md) tamamlar. Bu nedenle prices kaynağına bir **fiyat
> süreksizliği (corporate-action)** check'i eklendi — repair sonrası bu sinyal yeşil.

## Plandan sapmalar (gerekçeli)
1. `Status` = `StrEnum` (proje konvansiyonu `domain/enums.py`, ruff UP042).
2. `missing_factor_rate` yalnız **veri-güdümlü** faktörlere (piotroski, analyst, foreign,
   dilution, bank_quality) uygulanır; momentum/breakout scoring algoları + qvm yapısal
   olarak seçici (None ≠ 0, missing_as_zero) → None oranları sağlık sinyali taşımaz,
   yanlış-RED üretirdi (canlıda fifty_two_week 2/261, trend_leaders 51/261 — normal).
3. `pit_sanity` capital_events için SKIPPED (event_date = ilan tarihi, meşru biçimde
   gelecekte olabilir — duyurulmuş 2026-12-16 temettüsü gibi → sahte look-ahead alarmı önlenir).

## Doğrulama
- `ruff check` temiz · `pytest` **87 geçti** (mevcut 34 + yeni 53) · `npm run build` temiz.
- Canlı `/api/health/data` · `/data/{id}` (bilinmeyen → 404) · `/manifest` anlamlı JSON
  döndürür; ardışık çağrılarda deterministik; sayfa light+dark render edilir. Hiçbir
  koleksiyon mutasyona uğramadı; test API ayrı portta koşturuldu (8011 dev sunucusuna dokunulmadı).
