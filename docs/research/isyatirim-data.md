# İş Yatırım Şirket Kartı Verisi → BIST Quant Motoru (Araştırma + Beyin Fırtınası)

> **Statü:** Araştırma notu. Kod yok, ingest yok. Amaç: İş Yatırım'ın
> (isyatirim.com.tr) zengin şirket-kartı verisini mevcut quant-v2 faktör
> motoruna besleme fizibilitesi, endpoint envanteri ve faktör eşlemeleri.
> Mevcut durum: fundamentals + analist verisi **yfinance**'ten geliyor
> (`fundamentals`, `analyst_data` koleksiyonları). Bu doküman İş Yatırım'ı
> bir **ikinci, yerli, daha zengin kaynak** olarak değerlendirir.

---

## 1. Özet

İş Yatırım'ın şirket kartı (`sirket-karti.aspx`) ve arkasındaki AJAX/JSON
endpoint'leri, yfinance'in BIST için sağladığından **belirgin biçimde daha
zengin ve yerli** bir veri seti sunar. Üç ana kazanç var:

1. **Yabancı oranı (takas) trendi** — yfinance'te yok. Screener endpoint'i
   "Yabancı Oranı son 1 hafta / 1 ay değişimi (baz puan)" alanlarını hazır
   verir. Bu, BIST'e özgü, akademik literatürde sinyal değeri kanıtlanmış
   bir akış faktörü (smart-money / flow). **En yüksek marjinal sinyal.**
2. **Yerli, tutarlı temel oranlar** — F/K, PD/DD, FD/FAVÖK, FD/Satışlar,
   ROE, ROA, net borç, halka açıklık + bunların **tarihsel ortalamaları**
   (mevcut oran / tarihsel ort. = ucuz/pahalı z-skoru için hazır). yfinance
   BIST'te bu oranları çoğu zaman boş/yanlış döndürür.
3. **Sermaye hareketleri (bedelli/bedelsiz/temettü)** — `GetSermayeArttirimlari`
   endpoint'i tam tarihçeyi tarih damgalı verir. Bedelli artırım = dilüsyon
   sinyali (negatif), bedelsiz/temettü = ayarlama. yfinance split/dividend
   tarihçesi BIST'te eksik/gürültülü.

**Uyarı (kritik):** Endpoint'lerin **çoğu nokta-bazlı / cari** değerleri
döndürür (bugünkü F/K, bugünkü yabancı oranı). Backtest için bunlar
look-ahead'siz kullanılamaz; yalnızca **canlı sinyal (compute-signals)** ve
gözlem (observability) için uygundur. Backtest'e girmesi için yalnızca
**tarih damgalı** veriler kullanılmalı: (a) `MaliTablo` (yayın gecikmesiyle
PIT'leştirilebilir), (b) `GetSermayeArttirimlari` (olay tarihli), (c) günlük
yabancı oranı tarihçesi (eğer günlük snapshot biriktirilirse). Cari oranlar
ancak **ileriye dönük** (bugünden itibaren) snapshot olarak biriktirilerek
zamanla PIT serisine dönüşür — bkz. §6.

**İlk ingest önerisi (özet):** (1) günlük yabancı-oranı snapshot biriktirme
→ "yabancı akışı" gözlem faktörü; (2) `MaliTablo` kalemleri → mevcut
Piotroski/QVM'yi BIST-yerli veriyle güçlendirme; (3) `GetSermayeArttirimlari`
→ dilüsyon gözlem bayrağı. Detaylı yol haritası §7.

---

## 2. Veri Envanteri

Şirket kartı + bağlı endpoint'lerden çıkarılabilen veriler. "Tür" sütunu:
**Cari** = nokta-bazlı bugünkü değer (PIT değil), **Olay** = tarih damgalı
olay (PIT-güvenli), **Seri** = zaman serisi (PIT-güvenli), **Snapshot** =
ileriye dönük biriktirilerek PIT olur.

| # | Veri | Türkçe etiket (sitedeki) | Tür | Kaynak endpoint | yfinance'te var mı? |
|---|---|---|---|---|---|
| 1 | F/K | "F/K" (Cari Değerler) | Cari | Screener (`28`) / sirket-karti HTML | Kısmen, güvenilmez |
| 2 | PD/DD | "PD/DD" | Cari | Screener (`30`) / HTML | Kısmen |
| 3 | FD/FAVÖK | "FD/FAVÖK" | Cari | Screener (`29`) / HTML | Hayır |
| 4 | FD/Satışlar | "FD/Satışlar" | Cari | Screener (`31`) / HTML | Hayır |
| 5 | Piyasa değeri | "Piyasa Değeri (mn TL / mn $)" | Cari | Screener (`8`/`9`) / HTML | Evet |
| 6 | Net borç | "Net Borç" | Cari | sirket-karti HTML | Kısmen |
| 7 | Halka açıklık oranı | "Halka Açıklık Oranı %" | Cari | Screener (`11`) / HTML | Hayır |
| 8 | **Yabancı oranı (cari)** | "Yabancı Oranı %" | Cari | Screener (`40`) / HTML | **Hayır** |
| 9 | **Yabancı oranı 1H/1A değişimi** | "Yabancı Oranı Son 1 Haftalık/Aylık Değişimi (Baz)" | Cari | Screener (`44`/`45`) | **Hayır** |
| 10 | ROE (özsermaye kârlılığı) | "Cari ROE" | Cari | Screener (`422`) | Kısmen |
| 11 | ROA (aktif kârlılığı) | "Cari ROA" | Cari | Screener (`423`) | Kısmen |
| 12 | Net kâr marjı | "Net Kar Marjı %" | Cari | Screener (`119`) | Kısmen |
| 13 | FAVÖK marjı | "FAVÖK Marjı %" | Cari | Screener (`120`) | Hayır |
| 14 | Tarihsel ort. F/K | "Tarihsel Ort. F/K" | Cari | Screener (`126`) | Hayır |
| 15 | Tarihsel ort. PD/DD | "Tarihsel Ort. PD/DD" | Cari | Screener (`127`) | Hayır |
| 16 | Tarihsel ort. FD/FAVÖK | "Tarihsel Ort. FD/FAVÖK" | Cari | Screener (`128`) | Hayır |
| 17 | Temettü verimi (cari/5Y ort) | "Temettü Verimi %" | Cari | Screener (`33`/`38`) | Kısmen |
| 18 | Hedef fiyat | "Hedef Fiyat (TL)" | Cari | Screener (`51`) / Sermaye API / HTML | Kısmen |
| 19 | Getiri potansiyeli (upside) | "Getiri Potansiyeli %" | Cari | Screener (`61`) / HTML | Kısmen |
| 20 | Analist önerisi | "Öneri" (AL/TUT/SAT) | Cari | Sermaye API (`ONERI`) / HTML | Kısmen |
| 21 | Endeks ağırlığı | "BIST 100/50/30 Endeks Ağırlığı" | Cari | Screener (`375/376/377`) | Hayır |
| 22 | **Mali tablo (bilanço)** | "Mali Tablolar – Bilanço" | Seri | `MaliTablo` (itemCode 1xxx/2xxx) | Çok kısıtlı |
| 23 | **Mali tablo (gelir tablosu)** | "Gelir Tablosu" | Seri | `MaliTablo` (3xxx) | Çok kısıtlı |
| 24 | **Mali tablo (nakit akış)** | "Nakit Akış" | Seri | `MaliTablo` (4xxx) | Çok kısıtlı |
| 25 | **Temettü tarihçesi** | "Temettü" (nakit, oran/tutar) | Olay | `GetSermayeArttirimlari` (`SHT_KODU=04`) | Kısmen |
| 26 | **Bedelli sermaye artırımı** | "Bedelli" (`SHHE_BDLI_ORAN`) | Olay | `GetSermayeArttirimlari` (`SHT_KODU` 01/03) | Hayır |
| 27 | **Bedelsiz sermaye artırımı** | "Bedelsiz İç Kaynak / Temettüden" | Olay | `GetSermayeArttirimlari` (02/03/09) | Split olarak kısmen |
| 28 | Ortaklık yapısı | "Ortaklık Yapısı" (name, %) | Cari | sirket-karti HTML (`OrtaklikYapisidata` JS) | Hayır |
| 29 | Tahmin/projeksiyon | "Satışlar/FAVÖK/Net Kar 2025–2028" | Cari | sirket-karti HTML / mali tablo özet | Hayır |
| 30 | Faaliyet alanı / künye | "Faal Alanı", "Ünvanı" | Statik | sirket-karti HTML | Evet (sector/industry) |
| 31 | Tarihsel fiyat + USD bazlı | OHLC, hacim, USD fiyat, endeks | Seri | `HisseTekil` | Evet (yfinance OHLC) |
| 32 | Tarihsel oran serisi | "Temel Değerler ve Oranlar" (zaman içinde F/K vs) | Seri | `Temel-Degerler-Ve-Oranlar.aspx` (HTML tablo) | Hayır |

---

## 3. Erişim / Endpoint'ler

İş Yatırım, sitenin kendi kullandığı SharePoint-tabanlı (`_layouts/15/...`)
AJAX/JSON servislerini açar. **Resmî/desteklenen bir API değildir** (kullanım
şartlarına dikkat). İki ailesi var:

- **`Data.aspx/<Method>`** — basit GET, querystring parametreli, JSON döner
  (`{"value": [...]}`). Genelde **session/cookie gerektirmez**, anonim
  erişilebilir. URL'ye `.json` eklenebilir ama gerekmiyor.
- **`CompanyInfoAjax.aspx/<Method>`** — ASP.NET WebMethod, **POST**, JSON
  payload, **`{"d": "<JSON-string>"}`** sarmalıyla döner (string içinde
  JSON; iki kez parse). **Session cookie gerekir**: önce şirket-kartı veya
  arama sayfasını GET edip `ASP.NET_SessionId` cookie'sini almak gerekiyor.

> Kaynak: `urazakgul/isyatirimhisse` ve `saidsurucu/borsapy` açık kaynak
> Python kütüphanelerinin endpoint kullanımı tersine mühendislikle çıkarıldı
> (bkz. §8 Kaynaklar). Aşağıdaki URL/param/yanıt şekilleri bu kodlardan
> birebir doğrulanmıştır.

### 3.1 Mali Tablolar — `Data.aspx/MaliTablo` (GET)

Bilanço + gelir tablosu + nakit akışı **tek çağrıda birleşik** döner;
satırlar `itemCode` ön ekiyle ayrılır (1/2 = bilanço aktif/pasif, 3 = gelir
tablosu, 4 = nakit akış).

```
https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/Common/Data.aspx/MaliTablo
  ?companyCode=THYAO
  &exchange=TRY                 # TRY | USD
  &financialGroup=XI_29         # XI_29 (sanayi) | UFRS (banka) | UFRS_K (konsolide)
  &year1=2025&period1=3
  &year2=2025&period2=6
  &year3=2025&period3=9
  &year4=2025&period4=12        # çağrı başına EN FAZLA 4 dönem (year/period çifti)
```

- **period**: 3/6/9/12 (kümülatif çeyrek-sonu ayı). Çeyreklik için ardışık
  dönemler arası fark alınır; yıllık için period=12.
- **financialGroup**: Sanayi/ticaret = `XI_29`. Banka/finans = `UFRS`.
  Konsolide = `UFRS_K`. **Sektöre göre seçilmeli** (motorun banka/sigorta
  ayrımıyla doğrudan uyumlu — bkz. `EXCLUDED_SECTORS`).
- **Yanıt:** `{"value": [{"itemCode":"...", "itemDescTr":"...",
  "itemDescEng":"...", "value1":..., "value2":..., "value3":..., "value4":...}, ...]}`.
  `value1..4` sırasıyla `year1/period1 .. year4/period4`'e karşılık gelir.
- **Geçmiş:** ~15 yıllık (yıllık) / ~40 çeyreklik veri erişilebilir
  (4'erli batch'lerle çekilir). **PIT için en uygun temel-veri kaynağı**
  (dönem-sonu + yayın gecikmesiyle).

### 3.2 Tarihsel Fiyat — `Data.aspx/HisseTekil` (GET)

```
https://www.isyatirim.com.tr/_layouts/15/Isyatirim.Website/Common/Data.aspx/HisseTekil
  ?hisse=THYAO&startdate=01-06-2023&enddate=09-06-2026
```

- Tarih formatı **`dd-mm-yyyy`**. `.json` suffix opsiyonel.
- **Yanıt:** `{"value":[{...}]}`. Sütunlar arasında `HGDG_HS_KODU` (kod),
  `HGDG_TARIH` (tarih), `HGDG_KAPANIS` (kapanış) kesin doğrulandı; ayrıca
  USD-bazlı fiyat ve endeks kapanışı gibi alanlar da döndüğü belirtiliyor
  (DOLAR_BAZLI_FIYAT, ENDEKS_KAPANIS vb. — tam set kütüphane README'lerinde
  enümere edilmemiş, ingest öncesi bir örnek çağrıyla teyit edilmeli).
- **Not:** Fiyat verisi motorda zaten yfinance'ten geliyor. Bu endpoint'in
  asıl değeri **USD-bazlı fiyat ve düzeltme tutarlılığı** (BIST temettü/
  bedelsiz düzeltmesi yfinance'ten farklı olabilir). İkincil öncelik.

### 3.3 Temettü + Sermaye Artırımları — `CompanyInfoAjax.aspx/GetSermayeArttirimlari` (POST)

```
POST https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/StockInfo/CompanyInfoAjax.aspx/GetSermayeArttirimlari
Content-Type: application/json; charset=UTF-8
X-Requested-With: XMLHttpRequest
Referer: https://www.isyatirim.com.tr/tr-tr/analiz/hisse/Sayfalar/sirket-karti.aspx?hisse=THYAO
Cookie: ASP.NET_SessionId=...   # ÖNCE sirket-karti.aspx GET edilerek alınır

Body: {"hisseKodu":"THYAO","hisseTanimKodu":"","yil":0,"zaman":"HEPSI",
       "endeksKodu":"09","sektorKodu":""}
```

- **Yanıt:** `{"d": "<JSON-string>"}` → string parse edilince
  `[{...olay...}, ...]`. İlgili alanlar:
  - `SHT_KODU`: olay tipi — `01` Bedelli, `02` Bedelsiz (iç kaynak),
    `03` Bedelli+Bedelsiz, `04` **Nakit temettü**, `09` Bedelsiz temettü
    (hisse temettüsü). (07/79/90/99 = idari/teknik, atlanır.)
  - `SHHE_TARIH`: olay tarihi (ms epoch) — **tarih damgalı, PIT-güvenli**.
  - Temettü: `SHHE_NAKIT_TM_ORAN` (brüt %), `SHHE_NAKIT_TM_ORAN_NET`,
    `SHHE_NAKIT_TM_TUTAR`.
  - Sermaye: `SHHE_BDLI_ORAN` (bedelli oran), `SHHE_BDSZ_IK_ORAN`
    (bedelsiz iç kaynak), `SHHE_BDSZ_TM_ORAN` (bedelsiz temettüden),
    `HSP_BOLUNME_SONRASI_SERMAYE` (artırım sonrası sermaye).
- **Bonus:** Aynı yanıttaki kayıtlarda `ONERI`, `HEDEF_FIYAT`, `GETIRI_POT`
  alanları da bulunur → analist önerisi/hedef fiyat/upside buradan da alınır
  (borsapy `get_recommendations` bunu kullanır). **Cari** (PIT değil).

### 3.4 Gelişmiş Hisse Arama (Screener) — `CompanyInfoAjax.aspx/getScreenerDataNEW` (POST)

Tek çağrıda **tüm evren için** cari oranları toplu çeken en verimli yol.
Yabancı oranı değişimi, tarihsel ort. oranlar, ROE/ROA, hedef fiyat hepsi
burada.

```
POST .../tr-tr/analiz/_Layouts/15/IsYatirim.Website/StockInfo/CompanyInfoAjax.aspx/getScreenerDataNEW
Content-Type: application/json; X-Requested-With: XMLHttpRequest
Cookie: ASP.NET_SessionId=...  # gelismis-hisse-arama.aspx GET ile alınır (+ __REQUESTDIGEST)

Body: {"sektor":"","endeks":"","takip":"","oneri":"",
       "criterias":[["7","1","50000","False"]],   # [kriterID, min, max, required]
       "lang":"1055"}                              # 1055 = Türkçe
```

- **Yanıt:** `{"d":"<JSON-string>"}` → `[{"Hisse":"THYAO - Türk Hava
  Yolları", "<kriterID>": "deger", ...}, ...]`.
- **Kriter ID haritası (borsapy'den doğrulanmış, seçme):**

  | ID | Kriter | ID | Kriter |
  |---|---|---|---|
  | 7 | Kapanış (TL) | 40 | **Cari Yabancı Oranı %** |
  | 8/9 | Piyasa Değeri (mn TL / mn $) | 44 | **Yabancı Oranı 1H Değişim (baz)** |
  | 11 | Halka Açıklık % | 45 | **Yabancı Oranı 1A Değişim (baz)** |
  | 28 | Cari F/K | 51 | Hedef Fiyat (TL) |
  | 29 | Cari FD/FAVÖK | 61 | Getiri Potansiyeli % |
  | 30 | Cari PD/DD | 422 | Cari ROE |
  | 31 | Cari FD/Satışlar | 423 | Cari ROA |
  | 33/38 | Temettü Verimi (2024 / 5Y ort) % | 119/120 | Net Kâr / FAVÖK Marjı % |
  | 126/127/128 | Tarihsel Ort. F/K / PD/DD / FD/FAVÖK | 375/376/377 | BIST100/50/30 ağırlığı |

- **Not:** API en az bir `criterias` çifti (min+max) ister. Tüm evreni
  çekmek için geniş bir fiyat aralığı (örn. `["7","1","50000","False"]`)
  yeterli; istenen ID'ler yanıtta sütun olarak döner.
- Yardımcı: kriter listesi `Data.aspx/StockScreenerGenelKriterler`,
  hiyerarşi `Data.aspx/HisseHiyerasi`.

### 3.5 Şirket Kartı HTML (`sirket-karti.aspx`)

JSON'da olmayan birkaç blok yalnızca HTML'de:

```
https://www.isyatirim.com.tr/tr-tr/analiz/hisse/Sayfalar/sirket-karti.aspx?hisse=THYAO
```

- **Cari Değerler** tablosu: `<th>F/K</th><td>...</td>` çiftleri (regex ile
  ayrıştırılır) — F/K, PD/DD, FD/FAVÖK, Piyasa Değeri (mnTL), Net Borç,
  Halka Açıklık, Yabancı Oranı. Sayılar tr-TR (binlik `.`, ondalık `,`).
- **Ortaklık yapısı:** sayfada `var OrtaklikYapisidata = [{name:'...', y:50.88}, ...]`
  JS değişkeni (regex + JSON normalize).
- **Faal Alanı / künye:** `<th>Faal Alanı</th><td>...</td>`.
- HTML kırılgan; mümkünse §3.4 screener tercih edilir. Bağlantı instabil →
  retry/backoff gerekir (borsapy 3 deneme, 1s/2s backoff yapıyor).

### 3.6 Anti-bot / Auth / Saygı

- **Session:** `Data.aspx/*` çoğunlukla anonim. `CompanyInfoAjax.aspx/*`
  için önce ilgili sayfayı GET edip `ASP.NET_SessionId` (ve screener'da
  `__REQUESTDIGEST`) almak gerekir; `Referer` + `X-Requested-With:
  XMLHttpRequest` başlıkları beklenir.
- **SSL:** Sertifika zinciri sorunlu olabiliyor; kütüphaneler `truststore`
  enjeksiyonu veya `verify=False` kullanıyor. İdeali `truststore`.
- **Rate limit / IP ban:** Resmî limit yok ama yoğun çekim güvenlik
  önlemlerini tetikler / IP banlatabilir. Kütüphane dokümanları açıkça
  "hızı makul tut, sık çekilen veriyi yerelde sakla" diyor. **Günde bir
  toplu çekim (off-hours) + Mongo'da cache** yaklaşımı motorun günlük tarama
  ritmiyle (1×/gün) uyumlu.
- **Resmiyet:** Bu endpoint'ler resmî/garantili API değil; şema habersiz
  değişebilir. Üretimde şema-sürüm kontrolü + graceful-degrade şart.

---

## 4. Algoritma Eşlemeleri

Motor sözleşmesi: `compute(ctx) -> AlgorithmResult(score 0–100|None, features, version)`,
stateless, `score=None ≠ 0`. Skorlayan faktör combiner'ı `missing_as_zero`
(payda hep tüm scoring ağırlıkları). Aşağıda her zengin datum için
faktör önerisi + "skor adayı mı yoksa yalnız-gözlem mi" + PIT durumu.

| Veri | Önerilen faktör | Tip | Fikir / formül taslağı | Skor adayı? | PIT durumu |
|---|---|---|---|---|---|
| Yabancı oranı 1A/1H değişimi (44/45) | **`foreign_flow`** (YENİ) | Akış | Yabancı oranı baz-puan değişimi → cross-sectional rank; pozitif akış = alım baskısı. Momentum/sektör-rotasyonla aynı "para akışı" ailesi | **Evet** (OOS backtest sonrası) | Backtest için günlük snapshot biriktirilmeli (cari→seri) |
| Yabancı oranı cari (40) | `foreign_flow` özniteliği | Akış | Seviye + trend birlikte; düşük seviye + artış = erken giriş | Gözlem→aday | Snapshot |
| FD/FAVÖK (29) + Net borç/FAVÖK | `quality_value_momentum` güçlendirme | Değer/Kalite | Mevcut QVM'ye yerli FD/FAVÖK + kaldıraç eklenir; net borç/FAVÖK yüksek = veto/ceza | Mevcut faktör besler | MaliTablo (PIT) + cari oran |
| Tarihsel ort. F/K-PD/DD-FD/FAVÖK (126/127/128) | **`valuation_zscore`** (YENİ gözlem) | Değer | (cari oran − tarihsel ort.)/dağılım → "kendine göre ucuz mu". Mutlak değil göreli değerleme | Gözlem önce, sonra aday | Cari; tarihsel ort. siteden gelir |
| ROE/ROA (422/423) + trend | `piotroski_fscore` / `quality_value_momentum` | Kalite | ROE seviyesi + ΔROE (MaliTablo'dan yıllık) Piotroski'nin ROA-artış kriterini yerli veriyle besler | Mevcut faktör besler | MaliTablo (PIT) |
| MaliTablo (bilanço/gelir/nakit) | `piotroski_fscore` (yerli kaynak) | Kalite | 9 Piotroski kriteri (ROA, CFO, Δkaldıraç, Δcari oran, Δmarj, Δdevir, hisse ihracı) — hepsi MaliTablo + Sermaye API'den hesaplanabilir; yfinance BIST boşluklarını kapatır | Mevcut faktör besler (banka/sigorta hariç) | **PIT-güvenli** (dönem-sonu + yayın gecikmesi) |
| Bedelli artırım (SHT_KODU 01/03) | **`dilution_flag`** (YENİ gözlem/veto) | Kalite | Son N ayda bedelli artırım = hisse sayısı dilüsyonu → negatif bayrak; ağır dilüsyon → veto adayı | Gözlem önce | **Olay-tarihli, PIT-güvenli** |
| Bedelsiz/temettü (02/04/09) | Fiyat düzeltme + temettü verimi özniteliği | Bağlam | Fiyat serisini doğru düzeltmek + temettü verimi; bedelsiz nötr | Gözlem | **Olay-tarihli, PIT-güvenli** |
| Hedef fiyat (51) + öneri (ONERI) + upside (61) | `analyst_consensus` (yerli kaynak) | Analist | Mevcut analyst_consensus'u (yfinance) İş Yatırım yerli konsensüsüyle **ikinci kaynak/çapraz doğrulama**; upside × öneri eğilimi | Mevcut gözlem faktörü besler | Cari (PIT değil); snapshot biriktir |
| Temettü verimi 5Y ort (38) | `quality_value_momentum` özniteliği | Değer | Sürdürülebilir temettü = kalite/değer; tek başına zayıf | Gözlem | Cari |
| Net kâr / FAVÖK marjı (119/120) | `quality_value_momentum` / yeni `profitability` | Kalite | Marj seviyesi + trend (MaliTablo) | Mevcut faktör besler | MaliTablo (PIT) |
| Halka açıklık (11) + ortaklık yapısı | Likidite/risk özniteliği | Bağlam | Düşük free-float = manipülasyon/likidite riski; mevcut ADV20 kapısını tamamlar | Gözlem | Cari |
| Endeks ağırlığı (375/376/377) | Evren/likidite filtresi özniteliği | Bağlam | Endeks üyeliği + ağırlık = kurumsal ilgi/likidite proxy | Gözlem | Cari |
| USD-bazlı fiyat (HisseTekil) | Backtest raporlama | Bağlam | TRY-nominal getiriyi USD ile çapraz kontrol (docs/REPORT.md TRY uyarısı) | Hayır (raporlama) | Seri (PIT-güvenli) |

**Combiner uyumu:** Yeni skorlayan faktör (`foreign_flow`) eklenirse
`missing_as_zero` paydası büyür → tüm etiket eşikleri (50/40/30) yeniden
kalibre edilmeli (CLAUDE.md invariant #3). Bu yüzden öneri: **önce gözlem
olarak ekle**, OOS backtest marjıyla kanıtlanınca scoring'e terfi
(docs/BACKTEST.md kalibrasyon disiplini; gözlem→scoring terfisi sadece
out-of-sample kanıtla).

---

## 5. Banka / Sigorta Boşluğunu Kapatma

Motor şu an banka/sigortayı kasıtlı dışlıyor (`EXCLUDED_SECTORS`;
`bank_quality_veto` PIT veri yok diye kapalı). İş Yatırım bunu doğrudan
çözebilir:

- `MaliTablo` **`financialGroup=UFRS`** banka mali tablolarını verir
  (sanayi `XI_29`'dan farklı şema). Yani banka-özel kalite/değer faktörleri
  için **yerli, dönem-tarihli (PIT)** veri mevcut.
- Bu, CLAUDE.md "Sonraki: banka/sigorta veri+algo" kapsamıyla birebir
  örtüşür. İş Yatırım, "point-in-time banka oranı tarihçesi" eksikliğini
  doldurmak için en pratik kaynak.

---

## 6. Look-ahead / Point-in-Time (PIT) Notları

CLAUDE.md invariant #5: her şey `at` üzerinden, `df[df.index <= at]`.
Backtest standardı sabit 3 yıl. Bu disiplin İş Yatırım verisi için
**kritik** çünkü çoğu endpoint **cari** değer döndürür.

1. **Cari oranlar look-ahead'lidir.** Screener'daki F/K, yabancı oranı,
   hedef fiyat = *bugünkü* değerler. Geçmiş bir tarih için tarihsel değeri
   vermezler. Backtest'te 2023'ün bir gününe bugünkü F/K'yı koymak =
   look-ahead. → **Cari verileri yalnızca `compute-signals` (canlı) ve
   gözlem UI'da kullan; backtest faktör girdisi yapma.**
2. **MaliTablo PIT-leştirilebilir.** Dönem-sonu (2024/12) verisi o tarihte
   bilinmez; **yayın gecikmesi** uygulanmalı (KAP bildirim takvimi:
   yıllık ~+10 hafta, çeyreklik ~+6 hafta — borsapy'nin yayın takvimi
   varsayımı: Q1→May/Haz, Q2→Ağu/Eyl, Q3→Kas/Ara, Q4→Şub/Mar). Ingest'te
   her kaleme **`available_at = donem_sonu + gecikme`** damgası şart;
   faktör `available_at <= at` filtresiyle okumalı. (Mümkünse gerçek KAP
   bildirim tarihi kullanılmalı; sabit gecikme yaklaşımdır.)
3. **Sermaye/temettü olayları PIT-güvenli.** `SHHE_TARIH` gerçek olay
   tarihi → doğrudan `available_at`. `dilution_flag` backtest'e güvenle
   girebilir.
4. **Yabancı oranı serisi yok → biriktir.** Geçmiş günlük yabancı oranı
   serisini endpoint geriye dönük vermiyor (cari + son 1H/1A değişim).
   Backtest'te kullanmak için **bugünden itibaren günlük snapshot
   biriktirip** kendi tarih damgalı serini kurmak gerekir (örn. `foreign_ratio_history`
   koleksiyonu, günlük). İlk birkaç ay yalnızca canlı sinyal; backtest
   penceresi snapshot biriktikçe açılır. (Alternatif: İş Yatırım "Günlük
   Yabancı Oranları" PDF arşivinden tarihsel rekonstrüksiyon — emek yoğun.)
5. **Cari oranları da snapshot'la** (screener'ı günlük çek, tarih damgala)
   → zamanla F/K, ROE, hedef fiyat için kendi PIT serin oluşur; bu, mevcut
   yfinance-gözlem faktörlerini ileride backtest-edilebilir hale getirir.
6. **Determinizm:** tie-break `(value, symbol)` korunmalı; İş Yatırım
   sayıları tr-TR (ondalık `,`) → parse'ta locale tutarlılığı.

---

## 7. Öncelikli Yol Haritası

Sinyal değeri × düşük efor × PIT-güvenlik önceliklendirmesi. Hepsi
**gözlem/ingest** olarak başlar; scoring'e terfi yalnız OOS backtest marjıyla.

| Sıra | İş | Endpoint | Çıktı | Efor | Neden ilk |
|---|---|---|---|---|---|
| **1** | **Günlük yabancı-oranı snapshot biriktirme** | `getScreenerDataNEW` (ID 40/44/45, tüm evren tek çağrı) | `foreign_ratio_history` koleksiyonu (günlük, tarih damgalı) → ileride `foreign_flow` gözlem faktörü | Düşük–Orta | yfinance'te **hiç yok**, BIST'e özgü en yüksek marjinal sinyal; tek POST/gün tüm evreni kapsar; snapshot'a bugün başlamak gerek (geç başlarsan backtest penceresi gecikir) |
| **2** | **MaliTablo ingest (PIT-damgalı)** | `Data.aspx/MaliTablo` (XI_29 + UFRS) | `fundamentals` koleksiyonunu yerli, tam, dönem-tarihli kalemlerle güçlendir → Piotroski/QVM/ROE-trend | Orta | yfinance BIST temellerini çoğu zaman boş verir; PIT-güvenli; banka/sigorta boşluğunu (UFRS) da açar |
| **3** | **Sermaye/temettü olay ingest** | `GetSermayeArttirimlari` | `dilution_flag` gözlem + doğru fiyat düzeltme + temettü verimi | Düşük | Olay-tarihli (PIT-güvenli), tek POST/hisse, net negatif sinyal (bedelli) |
| **4** | **Cari oran snapshot (değerleme + analist)** | `getScreenerDataNEW` (28/29/30/31/126-128/422/423/51/61) | yfinance gözlem faktörlerine yerli ikinci kaynak; `valuation_zscore` (cari vs tarihsel ort.) | Düşük | Sıra 1 ile aynı çağrıya eklenir (marjinal efor ~0); çapraz doğrulama + göreli değerleme |
| **5** | **Yabancı akışını scoring'e terfi denemesi** | (Sıra 1 verisi) | `foreign_flow` skorlayan faktör + eşik yeniden kalibrasyonu | Orta–Yüksek | Yeterli snapshot birikince OOS backtest; başarılıysa combiner'a ekle + 50/40/30 yeniden kalibre |
| **6** | **HTML-only bloklar (ortaklık yapısı, free-float)** | `sirket-karti.aspx` HTML | Likidite/risk öznitelikleri (gözlem) | Orta | Kırılgan HTML parse; düşük öncelik, "nice-to-have" |

**Mimari uyum (CLAUDE.md):** Tüm ingest `modules/fundamentals` benzeri bir
modülde, Mongo erişimi yalnız `*/repository.py`'de; algoritmalar saf kalır.
Yeni koleksiyon önerileri: `foreign_ratio_history`, `capital_events`,
`isyatirim_ratios` (snapshot). yfinance'i **değiştirme**, yanına ikinci
kaynak ekle (sağlamlık + çapraz doğrulama). Off-hours tek toplu çekim +
cache; rate-limit'e saygı.

---

## 8. Kaynaklar

Endpoint URL'leri, parametreler ve yanıt şekilleri aşağıdaki açık kaynak
kütüphanelerin **kaynak kodundan** birebir doğrulanmıştır (resmî İş Yatırım
dokümanı yok):

- İş Yatırım Şirket Kartı (canlı doğrulama, THYAO): https://www.isyatirim.com.tr/tr-tr/analiz/hisse/Sayfalar/sirket-karti.aspx?hisse=THYAO
- `saidsurucu/borsapy` — `borsapy/_providers/isyatirim.py` (MaliTablo, GetSermayeArttirimlari, OneEndeks, ortaklık yapısı, cari değerler): https://github.com/saidsurucu/borsapy
- `saidsurucu/borsapy` — `borsapy/_providers/isyatirim_screener.py` (getScreenerDataNEW + kriter ID haritası): https://github.com/saidsurucu/borsapy/blob/master/borsapy/_providers/isyatirim_screener.py
- `urazakgul/isyatirimhisse` — `FetchFinancials.py` (MaliTablo param/yanıt), `FetchStockData.py` (HisseTekil): https://github.com/urazakgul/isyatirimhisse
- `urazakgul/veri-kaynaklari-python` (HisseTekil URL deseni + dd-mm-yyyy + .json): https://github.com/urazakgul/veri-kaynaklari-python
- HisseTekil endpoint (canlı): https://www.isyatirim.com.tr/_layouts/15/Isyatirim.Website/Common/Data.aspx/HisseTekil
- Temel Değerler ve Oranlar sayfası (tarihsel oran tablosu, HTML): https://www.isyatirim.com.tr/tr-tr/analiz/hisse/Sayfalar/Temel-Degerler-Ve-Oranlar.aspx
- Tarihsel Fiyat Bilgileri sayfası: https://www.isyatirim.com.tr/tr-tr/analiz/hisse/Sayfalar/Tarihsel-Fiyat-Bilgileri.aspx
- İş Yatırım Günlük Yabancı Oranları (tarihsel rekonstrüksiyon için arşiv): https://arastirma.isyatirim.com.tr/category/gunluk-raporlar/gunluk-yabanci-oranlari/

> **Uyarı:** Bu endpoint'ler İş Yatırım'ın resmî/desteklenen API'si değildir
> ve şirket tarafından doğrulanmamıştır. Şema habersiz değişebilir; kullanım
> şartlarına ve makul istek hızına uyulmalı. Üretim ingest'inde şema-sürüm
> kontrolü + graceful-degrade + Mongo cache zorunlu.
