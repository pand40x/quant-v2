# Banka & Sigorta Kalite Faktörleri için Eksik Verinin Edinilmesi (Araştırma)

> Durum: ARAŞTIRMA. Kod yok, yalnızca kaynak/erişim haritası.
> Bağlam: `quant-v2` tarayıcısı banka & sigorta kalite faktörlerini **veri olmadığı için
> kapalı** tutuyor (`fundamentals.ingest.EXCLUDED_SECTORS`). Non-financial'larda Piotroski
> F-skor vb. yfinance fundamentals'tan hesaplanıyor; bankalar/sigortacılar düzenleyici-spesifik
> metrikler ister. Faktör sözleşmesi (bkz. `docs/ALGORITHMS.md`): her faktör **0-100 veya None**
> döner, **stateless**, **point-in-time / look-ahead disiplini zorunlu**. `bank_quality_veto`
> şu an look-ahead riski nedeniyle kapalı — yalnızca güncel oran var, tarihçe yok.

---

## Özet

- **Banka, banka-bazında (per-bank) point-in-time veri için birincil kaynak = TBB** (Türkiye
  Bankalar Birliği). TBB her çeyrek "Banka Bazında Seçilmiş Tablolar/Rasyolar" yayımlar:
  toplam aktif, krediler, takipteki krediler (NPL), özkaynak, sermaye yeterliliği oranı (SYR/CAR),
  net kâr, ROE, net faiz geliri/marjı — **AKBNK, GARAN, YKBNK, ISCTR, VAKBN, HALKB, SKBNK, TSKB**
  dahil tüm bankalar tek tabloda. Format: Excel + PDF, çeyreklik, geçmiş 1996+.
- **BDDK** verisi **banka-bazında değil, sektör/grup-toplamı** (mevduat/kalkınma-yatırım/katılım
  + kamu/yerli özel/yabancı). Sektör benchmark'ı ve cross-sectional z-skor referansı için ideal,
  tek-hisse faktörü için yeterli değil. Aylık + haftalık + üçer aylık temel göstergeler.
- **KAP** = en doğru point-in-time kaynak: her bankanın resmi çeyreklik mali tablosu + dipnotları,
  **gerçek kamuya açıklanma tarihi** ile birlikte (damgalamanın altın standardı). Ham veri, parse
  maliyeti yüksek.
- **TCMB EVDS** = sektör seviyesinde makro/banka serileri, temiz API (JSON/CSV, seri kodu + tarih).
  Rejim/benchmark için pratik; banka-bazında değil.
- **Sigorta**: birincil kaynak **TSB** (Türkiye Sigorta Birliği) "Şirket Bazında Mali ve Teknik
  Tablolar" — **AKGRT, ANSGR, TURSG, AGESA** dahil şirket-bazında prim, teknik kâr, bileşik rasyo
  bileşenleri. **SEDDK** düzenleyici; sermaye yeterliliği oranı şirket-bazında düzenli/temiz
  yayımlanmaz (özkaynak verisi yalnızca Haziran & Aralık), dipnotlardan çıkarılır. KAP solo
  finansallar tamamlayıcı.
- **Minimal uygulanabilir veri seti (MVP) `bank_quality` için**: TBB çeyreklik banka-bazında
  Excel'lerden {SYR, NPL oranı, ROE, net faiz marjı, gider/gelir} + BDDK sektör ortalamasıyla
  cross-sectional normalizasyon. Her satır TBB yayım tarihiyle (çeyrek sonu + ~45-75 gün) damgalanır.
- **2026-06-03 uygulama durumu:** TBB'nin resmi `2024 Yıllık - Seçilmiş Rasyolar` dosyası statik
  `.xls` linkinden alındı ve `data/seed/tbb_secilmis_rasyolar_2024.xls` olarak eklendi. Parser artık
  `.xls` + yıllık çok-sheet formatını okuyup 10 BIST banka için `2024Y` {SYR, NPL, ROA, ROE, net
  faiz/varlık, gider/faaliyet brüt kâr} satırı üretiyor; konservatif `available_at=2025-06-29`.
  Mevcut banka koleksiyonu: 27 satır (7 IR seed, 10 İşY UFRS, 10 TBB resmi), PIT ihlali 0.

---

## Banka Metrikleri & Kaynaklar

### Hangi metrikler önemli (düzenleyici banka kalitesi)

| Metrik | TR adı | Yön | Yorum |
|---|---|---|---|
| CAR / SYR | Sermaye Yeterlilik Rasyosu | yüksek iyi | Yasal taban %12 (BDDK hedef); sermaye tamponu |
| NPL oranı | Takipteki Krediler / Toplam Krediler | düşük iyi | Aktif kalitesi çekirdeği |
| NIM | Net Faiz Marjı | yüksek iyi | Çekirdek kârlılık; faiz ortamına duyarlı |
| Cost/Income | Gider / Gelir (faaliyet) | düşük iyi | Operasyonel verimlilik |
| ROE | Özkaynak Kârlılığı | yüksek iyi | Toplam getiri; aşırı yüksek = risk işareti olabilir |
| ROA | Aktif Kârlılığı | yüksek iyi | Kaldıraçtan arındırılmış kârlılık |
| Likidite | LCR / Likidite Karşılama Oranı | yüksek iyi | BDDK raporlar; banka-bazında zor |
| NPL karşılık oranı | Takip karşılık / takip | yüksek iyi | Provizyon yastığı (dipnot) |

### Kaynaklar (URL + granülarite + frekans + tarihçe)

| Kaynak | URL | Granülarite | Metrikler | Format | Frekans / Gecikme | Tarihçe |
|---|---|---|---|---|---|---|
| **TBB — Banka Bazında Seçilmiş Tablolar/Rasyolar** | https://www.tbb.org.tr/istatistiki-raporlar/11236 ve /11237 ; yıllık örnek: https://www.tbb.org.tr/istatistiki-raporlar/2024-yillik-secilmis-rasyolar ; çeyreklik banka-bazında PDF örneği: https://www.tbb.org.tr/sites/default/files/raporlar/51248/ekler/Banka_Bazinda_Secilmis_Tablolar-Aralik_2022_0.pdf | **Per-bank** (tüm bankalar tek tabloda) | Aktif, krediler, **NPL**, özkaynak, **SYR**, net kâr, **ROE**, net faiz geliri, gider/gelir | **Excel (.xlsx) + PDF** | Çeyreklik (Mart/Haz/Eyl/Ara); yayım ~çeyrek sonu + 45-75 gün (banka raporlama süreleriyle hizalı) | 1996/1999+ |
| **TBB Veri Sistemi (Veri Sorgulama)** | https://verisistemi.tbb.org.tr/ | Per-bank + grup, parametrik sorgu | Bilanço/rasyo kalemleri | Web sorgu → Excel/CSV export | Çeyreklik | Çok yıl |
| **BDDK — Aylık Bülten (interaktif)** | https://www.bddk.org.tr/BultenAylik/ ; gelişmiş: https://www.bddk.org.tr/bultenaylik/tr/home/gelismis ; sayfa: https://www.bddk.org.tr/Veri/Detay/159 | **Grup/sektör toplamı** (fonksiyon: mevduat/kalkınma-yatırım/katılım; sahiplik: kamu/yerli özel/yabancı) — banka-bazında DEĞİL | Bilanço, kâr/zarar, krediler, SYR bileşenleri | İnteraktif tablo + Excel export (AJAX backend) | Aylık; gecikme ~1.5-2 ay | Çok yıl |
| **BDDK — Haftalık Bülten** | https://www.bddk.org.tr/bultenhaftalik ; https://www.bddk.org.tr/Veri/Detay/158 | Sektör/grup toplamı | Temel bilanço/likidite göstergeleri | İnteraktif + Excel | Haftalık | — |
| **BDDK — Üçer Aylık Temel Göstergeler** | https://www.bddk.org.tr/Veri/Detay/162 | Sektör + grup | **SYR, ROE, NIM, NPL oranı, likidite** (özet rasyolar) | Excel/PDF | Çeyreklik | **2012+** (TR+EN) |
| **BDDK — Veri Yayımlama Takvimi** | https://www.bddk.org.tr/Veri/Detay/71 | — | Yayım tarihleri (point-in-time damgalama için) | Sayfa/PDF | Yıllık takvim | — |
| **KAP — Finansal Raporlar** | https://kap.org.tr/tr ; bildirim sorgu: https://kap.org.tr/tr/bildirim-sorgu ; örnek: https://www.kap.org.tr/tr/Bildirim/1478876 | **Per-bank**, resmi mali tablo + dipnot | Her şey (NPL, SYR, karşılıklar, segment) + **kamuya açıklanma tarihi** | HTML + XBRL (KAP 4.0 / KGK taksonomi) | Çeyreklik; **gerçek ilan tarihi** mevcut | Çok yıl |
| **TCMB EVDS** | https://evds2.tcmb.gov.tr/ ; https://evds3.tcmb.gov.tr/ ; API: https://evds2.tcmb.gov.tr/service/evds/ | Sektör/makro seriler | Sektör SYR, NPL, krediler, mevduat, faiz | **JSON / CSV / XML / XLS, REST API (key)** | Aylık/haftalık | Uzun |
| **Banka IR sayfaları** (yedek) | ör. Halkbank https://www.halkbank.com.tr/tr/yatirimci-iliskileri/... ; Ziraat https://www.ziraatbank.com.tr/tr/yatirimci-iliskileri/... | Per-bank | Mali tablolar + sunum + KPI'lar | PDF/Excel | Çeyreklik | Banka bazlı |

**Sonuç (banka):** Per-bank point-in-time çekirdek = **TBB çeyreklik Excel** (kolay parse) + en
hassas tarih/dipnot için **KAP**. **BDDK + EVDS** = sektör benchmark / cross-sectional referans.

---

## Sigorta Metrikleri & Kaynaklar

### Hangi metrikler önemli

| Metrik | TR adı | Yön | Yorum |
|---|---|---|---|
| Bileşik rasyo | Bileşik (Combined) Rasyo | düşük iyi (<100) | Hasar + masraf / prim; teknik kârlılık çekirdeği |
| Hasar rasyosu | Hasar/Prim (Loss Ratio) | düşük iyi | Underwriting kalitesi |
| Teknik kâr | Teknik Kâr/Zarar | yüksek iyi | Branş teknik sonucu |
| Prim büyümesi | Prim Üretimi Büyümesi | bağlamsal | Reel (enflasyon-düzeltilmiş) bakılmalı |
| Sermaye yeterliliği | Sermaye Yeterliliği (özsermaye / gerekli özsermaye) | yüksek iyi (>%100) | SEDDK; Haz & Ara açıklanır |
| Konservasyon oranı | Konservasyon (saklama payı) | bağlamsal | Reasürans bağımlılığı |

### Kaynaklar

| Kaynak | URL | Granülarite | Metrikler | Format | Frekans / Gecikme | Tarihçe |
|---|---|---|---|---|---|---|
| **TSB — Şirket Bazında Mali ve Teknik Tablolar** | https://www.tsb.org.tr/tr/istatistik/finansal-tablolar/sirket-bazinda-mali-ve-teknik-tablolar | **Per-company** (AKGRT, ANSGR, TURSG, AGESA dahil tüm şirketler) | Prim, teknik kâr/zarar, hasar, bilanço, net kâr | Excel/PDF | Çeyreklik (Mart 2026 vb. yayımlanıyor); gecikme ~2-3 ay | Çok yıl |
| **TSB — Genel Sigorta Verileri (Prim/Adet)** | https://www.tsb.org.tr/tr/istatistik/genel-sigorta-verileri/prim-adet | Branş + şirket | Prim üretimi, poliçe adedi, pazar payı | Excel/web | **Aylık** | Çok yıl |
| **TSB — Sektör Raporları** | https://www.tsb.org.tr/content/Broadcasts/TSB_2023_YILI_SEKTOR_RAPORU.pdf | Sektör + şirket sıralamaları | Bileşik rasyo, teknik kâr, büyüme | PDF | Yıllık | Yıllık seri |
| **SEDDK** | https://www.seddk.gov.tr/ ; mevzuat: https://www.seddk.gov.tr/tr/mevzuat/sigortacilik/genelge-teblig-ve-sektor-duyurulari | Düzenleyici / sektör | Solvency mevzuatı, sektör duyuruları | PDF/HTML | Duyuru bazlı | — |
| **KAP — Sigorta finansalları** | https://kap.org.tr/tr/bildirim-sorgu | Per-company, resmi mali tablo + dipnot | Tümü + **ilan tarihi** | HTML + XBRL | Çeyreklik | Çok yıl |
| **Şirket IR — SEDDK Solo** | ör. https://www.turkiyesigorta.com.tr/yatirimci-iliskileri/sigorta/kutuphane/finansal-raporlar-ve-tablolar/seddk-solo | Per-company | SEDDK formatlı solo finansallar | PDF | Çeyreklik | Şirket bazlı |
| **TSB Analytics** (üçüncü taraf) | https://tsbanalytics.online/ | 56 şirket, 40+ branş | Loss ratio, prim, pazar payı, SEDDK uyum | Web (erişim 403 — kayıt/ödeme olası) | Periyodik | — |

**Sigorta uyarısı:** Sermaye yeterliliği oranı **şirket-bazında düzenli, temiz tablo halinde
yayımlanmaz** (özkaynak verisi yalnızca Haz & Ara). Bileşik rasyo TSB tablolarından türetilir
(doğrudan tek kolon olarak verilmeyebilir → hasar + masraf / prim ile hesapla). Bu nedenle sigorta
faktörü bankadan **daha zor**; öncelik bankada.

---

## Erişim Yöntemleri (endpoint / Excel / scraping notları)

- **TBB Excel/PDF (önerilen başlangıç):** `tbb.org.tr/istatistiki-raporlar/...` altındaki çeyreklik
  "Banka Bazında Seçilmiş Tablolar/Rasyolar" dosyalarını indir. `.xlsx` doğrudan parse edilebilir
  (pandas `read_excel`). PDF varyantları için `Banka_Bazinda_Secilmis_Tablolar-*.pdf` (tablo
  çıkarımı gerekir; Excel varsa tercih et). Dosya URL'leri tarih/dönem içerir → tarihsel toplu
  indirme kolay. **En düşük efor, en yüksek değer.**
- **TBB Veri Sistemi:** `verisistemi.tbb.org.tr` parametrik sorgu; muhtemelen AJAX backend → ağ
  sekmesinden JSON endpoint yakalanabilir. Toplu/otomatik çekim için incelenmeli.
- **BDDK interaktif bülten:** `bultenaylik` / `bultenhaftalik` sayfaları AJAX ile tablo çeker;
  arayüzden Excel export var. Ağ trafiğinden JSON endpoint çıkarılabilir. Yalnızca sektör/grup
  toplamı → faktör girdisi değil, **benchmark** için. NOT: `bddk.org.tr` üzerinde SSL/sertifika
  zinciri sorunu görüldü (otomatik fetch'te cert doğrulama hatası) — indirici tarafında uygun
  CA/sertifika ayarı gerekebilir.
- **TCMB EVDS API:** `https://evds2.tcmb.gov.tr/service/evds/?series=<KOD>&startDate=dd-mm-yyyy&endDate=dd-mm-yyyy&frequency=<n>&aggregationTypes=<avg|...>&type=json`. **API key 05.04.2024
  sonrası HTTP header'da** (`key: <api_key>`), URL'de değil. Hesap açıp anahtar alınır. Seri kodları
  EVDS arayüzünden seçilir; çoklu seri `-` ile ayrılır. Python: `evdspy` / `evds` paketleri,
  R: `EVDS` paketi mevcut. Banka serileri sektör seviyesinde.
- **KAP:** Resmi açık API yok; `kap.org.tr/tr/bildirim-sorgu` AJAX sorgu döner. Topluluk sarmalayıcı:
  `pykap` (BIST şirketi + bildirim tipi FR/ODA + tarih aralığı filtresi, pandas DataFrame),
  `kap-notifier` (yeni bildirim polling). Finansal raporlar HTML + **XBRL (KAP 4.0 / KGK taksonomi)**
  — XBRL parse en doğru kalem eşlemesini verir ama efor yüksek. **En değerli yanı: gerçek ilan
  tarihi** (point-in-time damgası).
- **TSB:** İstatistik sayfaları Excel/PDF; otomatik indirme için dosya URL kalıbı izlenir. 2026-06-03
  kontrolünde `Şirket Bazında Mali ve Teknik Tablolar` sayfası filtre + kullanıcı bilgisi/tek
  kullanımlık kod akışı gösteriyor; statik indirilebilir dosya linki yakalanmadı. TSB Analytics 403
  döndü → muhtemelen kayıt/abonelik gerektirir, birincil değil.

---

## Point-in-Time Damgalama

**İlke:** Her metrik, "veri o tarihte **kamuya açıktı**" damgasıyla saklanmalı; backtest yalnızca
`as_of <= bar_date` olan satırları görmeli. İki tarih ayrı tutulmalı: **referans dönemi**
(çeyrek sonu) ve **kamuya-açıklanma tarihi** (availability date).

**Bankalar için açıklanma gecikmeleri (BDDK/SPK mevzuatı):**
- Çeyreklik (Mart/Haz/Eyl) **konsolide olmayan**: borsada işlem gören banka ~**40-45 gün**;
  işlem görmeyen ~45 gün.
- Çeyreklik **konsolide**: borsada ~**50 gün**; işlem görmeyen ~55 gün; BDDK'ya teslim ~75 gün.
- Yıl sonu **konsolide olmayan**: borsada ~**60 gün**; **konsolide**: ~**70 gün** (işlem görmeyen
  3. ay sonu). BDDK'ya yıl sonu teslim Nisan sonu.

**Pratik damgalama kuralı (kaynak bazında):**
- **KAP**: en doğru — bildirimin gerçek **ilan tarihini** availability_date olarak kullan
  (altın standart). MKK/KAP yıllık "Finansal Raporların KAP'ta İlan Tarihleri" duyurusu beklenen
  tarihleri verir.
- **TBB çeyreklik Excel**: dosyanın yayım tarihi ~çeyrek sonu + 45-75 gün. Gerçek yayım tarihi yoksa
  **konservatif gecikme** uygula: çeyrek sonu + **75 gün** (konsolide üst sınır) → look-ahead'i
  garanti önler. Daha iyisi: TBB yayın takvimini / dosya tarihini availability_date al.
- **BDDK aylık/haftalık/üçer aylık**: BDDK **Veri Yayımlama Takvimi** (`/Veri/Detay/71`) availability
  tarihlerini verir. Aylık ~ay sonu + 1.5-2 ay; üçer aylık temel göstergeler ~çeyrek sonu + ~6 hafta.
- **Sigorta (TSB)**: çeyreklik tablolar ~çeyrek sonu + 2-3 ay; konservatif gecikme = çeyrek sonu +
  **90 gün**. **Sermaye yeterliliği özkaynak verisi yalnızca Haz & Ara** → bu metriği yalnızca o iki
  dönemde güncelle, aradaki çeyreklerde son bilineni taşı (forward-fill, ileri sızıntı yok).

**Saklama önerisi:** her metrik satırı `{ticker, period_end, as_of (availability_date), metric, value,
source}`. Faktör `compute(ctx)` yalnızca `as_of <= ctx.bar_date` filtreli en güncel satırı kullanır.
Bu, kapalı `bank_quality_veto`'nun Faz 2'de güvenle açılmasını sağlar (`ALGORITHMS.md`'deki
"point-in-time tarihçe Faz 2" notu).

---

## Öncelikli Edinme Planı

**Faz 1 — Banka MVP (en yüksek ROI):**
1. **TBB çeyreklik "Banka Bazında Seçilmiş Tablolar/Rasyolar" `.xlsx` indir** (tüm geçmiş dönemler).
   → verify: AKBNK/GARAN/YKBNK/ISCTR/VAKBN/HALKB/SKBNK/TSKB satırları + {SYR, NPL oranı, ROE, NIM,
   gider/gelir} kolonları okunuyor. Efor: **düşük** (Excel parse). **Durum:** 2024 yıllık resmi
   TBB `.xls` dosyası alındı, parser ve ingest çalışıyor; çeyreklik statik rasyolar bulunursa aynı
   `tbb_*_YYYYQn.xlsx/xls` kalıbıyla genişler.
2. **BDDK Üçer Aylık Temel Göstergeler** ile sektör ortalamalarını al (cross-sectional z-skor / saturasyon
   referansı). → verify: aynı dönem sektör SYR/NPL/ROE değerleri mevcut. Efor: düşük-orta.
3. **Point-in-time damgala**: her TBB satırına availability_date = dosya yayım tarihi (yoksa çeyrek
   sonu + 75 gün konservatif). → verify: rastgele dönemde `as_of` her zaman `period_end`'ten sonra.
4. Minimal `bank_quality` faktörü: {SYR, NPL, ROE, NIM, cost/income} → 0-100 (eksikse None),
   sektöre göreli z-skor. Veto'yu değil **scoring/observability** olarak başlat (ALGORITHMS.md:
   terfi yalnızca out-of-sample backtest ile).

**Faz 2 — Doğruluk & veto:**
5. **KAP ilan tarihleriyle** TBB damgalarını değiştir (gerçek availability). Gerekirse XBRL parse.
   → verify: KAP ilan tarihi ≈ TBB konservatif damgadan erken, look-ahead hâlâ yok.
6. Backtest doğrulaması sonrası `bank_quality_veto`'yu aç.

**Faz 3 — Sigorta:**
7. **TSB Şirket Bazında Mali ve Teknik Tablolar** indir; bileşik rasyo = (hasar + masraf)/prim ile
   türet; teknik kâr & prim büyümesi al. → verify: AKGRT/ANSGR/TURSG/AGESA için bileşik rasyo
   hesaplanıyor. Efor: **orta** (türetme + bileşik rasyo doğrudan kolon olmayabilir). **Açık:** TSB
   dosya indirme akışı kullanıcı formu/OTP istediği için otomatik kaynak URL'si henüz yok.
8. Sermaye yeterliliği: yalnızca Haz/Ara, dipnottan/şirket SEDDK Solo'dan; forward-fill. Efor: yüksek,
   düşük öncelik.

**Kaynak → metrik kısa eşlemesi:**
- SYR, NPL, ROE, NIM, cost/income (per-bank) → **TBB Excel** (parse) [+ KAP ilan tarihi]
- Sektör benchmark → **BDDK Üçer Aylık** / **EVDS API**
- Hassas dipnot + gerçek tarih → **KAP** (XBRL)
- Sigorta prim/teknik kâr/bileşik (per-company) → **TSB Excel**
- Sigorta solvency → **SEDDK / KAP dipnot / şirket IR** (zor, Haz&Ara)

---

## Kaynaklar

- TBB İstatistiki Raporlar: https://www.tbb.org.tr/istatistiki-raporlar/11236 , https://www.tbb.org.tr/istatistiki-raporlar/11237
- TBB Seçilmiş Rasyolar (2024 yıllık): https://www.tbb.org.tr/istatistiki-raporlar/2024-yillik-secilmis-rasyolar
- TBB Banka Bazında Seçilmiş Tablolar (örnek PDF): https://www.tbb.org.tr/sites/default/files/raporlar/51248/ekler/Banka_Bazinda_Secilmis_Tablolar-Aralik_2022_0.pdf
- TBB Veri Sistemi: https://verisistemi.tbb.org.tr/
- TBB Banka ve Grup Bilgileri (3 aylık): https://www.tbb.org.tr/istatistiki-raporlar/2025-haziran-banka-ve-grup-bilgileri-3-aylik-son-donem-karsilastirmali-bilanco
- BDDK Aylık Bülten: https://www.bddk.org.tr/Veri/Detay/159 , https://www.bddk.org.tr/bultenaylik/tr/home/gelismis
- BDDK Haftalık Bülten: https://www.bddk.org.tr/bultenhaftalik , https://www.bddk.org.tr/Veri/Detay/158
- BDDK Üçer Aylık Temel Göstergeler: https://www.bddk.org.tr/Veri/Detay/162
- BDDK Veri Yayımlama Takvimi (2026): https://www.bddk.org.tr/Veri/Detay/71
- BDDK Aylık Meta Veri: https://www.bddk.org.tr/BultenDosyalari/Home/Index/Aylik-MetaVeri
- KAP: https://kap.org.tr/tr , Bildirim Sorgu: https://kap.org.tr/tr/bildirim-sorgu
- KAP 4.0 / XBRL (KGK): https://www.kgk.gov.tr/DynamicContentDetail/6669/XBRL-ve-Taksonomi-kavramlar%C4%B1-neyi-ifade-
- pykap: https://github.com/cemsinano/pykap , kap-notifier: https://github.com/cahitihac/kap-notifier
- TCMB EVDS: https://evds2.tcmb.gov.tr/ , https://evds3.tcmb.gov.tr/ , Tüm Seriler: https://evds3.tcmb.gov.tr/tumSeriler
- EVDS API kullanımı (header key, örnek istek): https://urazakgul.github.io/python-blog/posts/post_9/ , https://www.scribd.com/document/800522379/EVDS-Web-Service-Usage-Guide
- evdspy (Python): https://pypi.org/project/evdspy/ , EVDS (R): https://algopoly.github.io/EVDS/
- Banka finansal rapor açıklanma süreleri (point-in-time): https://www.procompliance.net/faq/47-bankalarin-yillik-ve-ara-donem-finansal-raporlarinin-aciklanma-sureleri-nedir/
- KAP'ta finansal rapor ilan tarihleri (MKK 2025): https://www.mkk.com.tr/en/general-letters/1026-2025-yili-finansal-raporlarinin-kapta-ilan-tarihleri
- TSB Şirket Bazında Mali ve Teknik Tablolar: https://www.tsb.org.tr/tr/istatistik/finansal-tablolar/sirket-bazinda-mali-ve-teknik-tablolar
- TSB Genel Sigorta Verileri (Prim/Adet): https://www.tsb.org.tr/tr/istatistik/genel-sigorta-verileri/prim-adet
- TSB Sektör Raporu 2023: https://www.tsb.org.tr/content/Broadcasts/TSB_2023_YILI_SEKTOR_RAPORU.pdf
- SEDDK: https://www.seddk.gov.tr/ , Genelge/Tebliğ/Duyurular: https://www.seddk.gov.tr/tr/mevzuat/sigortacilik/genelge-teblig-ve-sektor-duyurulari
- SEDDK sermaye yeterliliği düzenlemesi (haber): https://sigortamedya.com.tr/seddkdan-sermaye-yeterliligi-duzenlemesi/
- Şirket IR örnek (Türkiye Sigorta SEDDK Solo): https://www.turkiyesigorta.com.tr/yatirimci-iliskileri/sigorta/kutuphane/finansal-raporlar-ve-tablolar/seddk-solo
- TSB Analytics (3. taraf): https://tsbanalytics.online/
