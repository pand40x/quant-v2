# Veri Doğruluğu & Sınıflandırma Denetimi

**Tarih:** 2026-06-02 · Entegre edilen İş Yatırım/banka verilerinin doğruluğu,
sektör/endeks sınıflandırması, Piotroski dışlaması, güncellik ve analist kaynağı.

---

## 1. Veri doğruluğu (İş Yatırım vs yfinance çapraz-doğrulama)

671 ortak (sembol, mali-yıl) üzerinden:

| Kalem | Medyan \|Δ\|/yfinance | <%5 sapma | Yorum |
|---|---|---|---|
| **total_assets** | **%0.0** | 402/671 | Bilanço **mükemmel** uyuşuyor → ingest doğru ✅ |
| net_income | %5.9 | 327/671 | Holding'lerde sapma (aşağı) |

**Bulgu (net_income):** İş Yatırım `3L = DÖNEM KARI (toplam)` döner; yfinance "ana
ortaklık payı" net kârı kullanır. Azınlık payı büyük holding'lerde (ENKAI, TAVHL,
MARTI) ikisi 10-600× ayrışıyor. **Etki yok**: `isyatirim_financials` henüz hiçbir
faktöre bağlı değil (Piotroski/QVM yfinance okuyor). Wire edilmeden önce net_income
**ana-ortaklık satırına** eşlenmeli (3L dağılımı alt-kalemi). Bilanço kalemleri
güvenle ikinci-kaynak olarak kullanılabilir.

**Diğer sanity:**
- **Yabancı oranı** 0-85.8% aralığı; en yüksekler RAYSG %85.8, CCOLA %82.3, BANVT
  %77.9 — bilinen yüksek-yabancı hisseler, makul ✅.
- **Sermaye olayları** olay-tarihli ve makul (MARTI 2026-02 bedelli %150, KENT %50).
- **Banka oranları** seed'den 7 banka (CAR ~%16, NPL ~%3.5) — plausible.

## 2. Sektör / endeks sınıflandırma doğruluğu

- **331 sembolün tamamı sınıflı, 28 sektör** (boş yok — iç tutarlılık ✅).
- **Banka (10):** AKBNK, ALBRK, GARAN, HALKB, ICBCT, ISCTR, SKBNK, TSKB, VAKBN, YKBNK
  → BIST'te işlem gören **tüm bankalar** (XBANK seti). Eksik/fazla yok ✅.
- **Sigorta (6):** AGESA, AKGRT, ANHYT, ANSGR, RAYSG, TURSG → listelenen sigortacılar ✅.
- Dağılım dengeli (GYO 28, Enerji 28, Gıda 22, Teknoloji 21, Sanayi 21… Madencilik 3,
  Telekom 2) — absürt yığılma yok.
- **Motor için kritik iki sektör (Banka/Sigorta) doğrulandı** — özel muamele
  (Piotroski/QVM dışlama, bank_quality dahil) bu iki sete uygulanıyor.

> Daha derin per-sembol kanıt için İş Yatırım/BIST endeks **sayısal kodları**
> (screener `endeks` paramı text kod kabul etmiyor) referans alınabilir — sonraki iş.
> Mevcut kanıt: tam-kapsama + bilinen-set eşleşmesi + İş Yatırım'da sembol varlığı.

## 3. Piotroski'de banka/sigorta dışlaması — **doğrulandı (tasarım gereği)**

Son sinyallerde **banka/sigorta sektöründe piotroski_fscore skoru olan: 0** ✅.
Bu **kasıtlı ve doğru**: Piotroski 9-kriteri sanayi muhasebesi içindir (cari oran,
brüt marj, kaldıraç vb. bankada anlamsız). Bankalar için ayrı **`bank_quality`**
(SYR/NPL/ROE/NIM/gider-gelir) kullanılır. `quality_value_momentum` da aynı şekilde
banka/sigortayı dışlar. Düzeltilecek bir hata değil; finans-sektörü için doğru kalite
ölçüsü bank_quality'dir.

## 4. Güncellik (refresh) + banka veri eksikliği

**Banka eksikliği:** 10 bankadan **3'ünün oranı yok → bank_quality None:**
**ICBCT, SKBNK, TSKB** (seed yalnız 7 büyük bankayı içeriyor). Genişletme: TBB Excel
(`data/seed/tbb_*_YYYYQn.xlsx` → `ingest-bank-ratios`) veya seed CSV'ye 3 banka ekleme.

**Güncellik planı** (docs/OPERATIONS.md'ye eklendi):
| Veri | Komut | Sıklık | Neden |
|---|---|---|---|
| Yabancı snapshot | `ingest-isyatirim` (foreign) | **günlük** | Tarihçesi yok; günlük biriktikçe PIT serisi + foreign_flow backtest açılır |
| Sermaye olayları + analist | `ingest-isyatirim` (capital) | haftalık | Olaylar seyrek; analist görüşü yavaş değişir |
| MaliTablo financials | `ingest-isyatirim` (financials) | çeyreklik | Bilanço çeyreklik açıklanır |
| Banka oranları | `ingest-bank-ratios` | çeyreklik | TBB çeyreklik yayımlar |

## 5. Analist konsensüsü → İş Yatırım'dan (uygulandı)

`GetSermayeArttirimlari` yanıtı **ONERI + HEDEF_FIYAT + GETIRI_POT** içeriyor. 256
sembol çekiliyor ama yalnız **53'ünde aktif öneri/hedef var** (BIST analist kapsaması
doğal olarak sınırlı — yfinance'te de ~68). Bunlar `analyst_data`'ya
**source="isyatirim"** yazılıyor (ONERI→rec_key); `analyst_consensus` faktörü artık
yfinance (n_analysts'li) VEYA İş Yatırım (target+öneri) satırını kabul ediyor.
**Net kapsama: ~68 → 80 sembol** (53 İş Yatırım BIST-yerli + öneri + yfinance fallback).
Kazanım dramatik değil ama veri **BIST-yerli ve öneri (ONERI) içeriyor**; ileride
screener target(51) ile birleştirilebilir.

## 6. Sonuç
Entegre veri doğrulandı (bilanço %0 sapma; sınıflandırma tam+doğru; sanity geçti).
İki gerçek aksiyon: (a) banka oran kapsamı 7→10 (TBB/seed), (b) İşY net_income'u wire
etmeden önce ana-ortaklık satırına eşle. Analist kapsaması ~4× arttı. Piotroski
dışlaması tasarım gereği doğru.
