# Backtest Metodolojisi — Standartlaştırılmış

Tek karşılaştırılabilir pencere son **3 yıl**dır. Standart motor aylık canlı
stratejinin aynı seçim, ağırlık ve nakit kurallarını uygular.

## Standart kurallar

| Parametre | Değer |
|---|---|
| Rebalance | Ayın ilk işlem günü kapanışından sinyal |
| Dolum | Sonraki işlem gününün **kesin** kapanışı; eksik barda geriye doldurma yok |
| Sepet | Top-12, sektör başına soft cap 2 |
| Ağırlık | `position_sizing` tek kaynağı; varsayılan inverse 120-günlük volatilite |
| Maliyet | 10 bps/yön slippage; giriş/çıkış çarpımsal hesaplanır |
| Stop | Giriş kapanışına göre −%10; ilk kapanış ihlalinde yapışkan çıkış |
| Stop nakdi | Hisse satışı T+2; sonra senaryo varsayımı `ppf_annual` ile PPF, sonraki rebalance'a kadar |
| Benchmark | XU100 al-tut |
| Maksimum düşüş | Günlük sepet yolu üzerinden; yalnız ay sonlarıyla sınırlı değil |

Her rebalance kaydı kesin `enter_date` ve `exit_date` taşır. Benchmark-set ve
frontend pencere raporları günlük equity curve indeksini ay dizisi sanmaz; bu iki
tarih arasını kullanır. Alt-pencere MaxDD de günlük eğriden hesaplanır.

Giriş barı olmayan hedef ağırlık nakitte kalır. Planlı çıkış gününde barı olmayan
pozisyon son gözlenebilir değerle işaretlenir ama `execution_valid=false` olur;
bu koşuyu API geçerli performans kanıtı olarak işaretlemez.

## Point-in-time evren

`ingest-listings`, Borsa İstanbul'un resmî ilk işlem tarihi ve kalıcı kot dışı
dosyalarını `listing_periods` koleksiyonuna yazar. Tarihsel çözüm şu kapıları
birlikte uygular:

1. `listed_at <= at <= delisted_at` (çıkış tarihi varsa),
2. sinyal gününde güncel işlem barı,
3. yalnız `ts <= at` üzerinden 20 günlük likidite.

Sektör seed yüklemesi eski kayıtları silmez; son dönemde kot dışına çıkan resmî
semboller de aday havuzuna eklenir. Resmî yaşam-döngüsü kapsamı tüm adayları
kapsamıyorsa `survivorship_safe=false` olur. Borsa İstanbul dosyaları tarihsel
sektör sınıflandırma değişikliklerini sağlamadığından şimdilik
`sector_history_safe=false` ve dolayısıyla `performance_evidence_valid=false`
döner: sayı araştırma için hesaplanabilir ama yeni ağırlık benimseme kanıtı sayılmaz.

## Kalibrasyon ve istatistik

- Kronolojik **TRAIN / VALIDATION / TEST** ayrımı vardır; iki sınırda da bir ileri
  getiri dönemi embargo edilir.
- Ağırlıklar TRAIN'de optimize edilir.
- Varyant yalnız VALIDATION'da seçilir.
- Üretim default'u da VALIDATION adayları arasındadır; default kazanırsa alternatif
  TEST'te ikinci şans alamaz.
- Seçilen tek varyant, daha önce dokunulmamış TEST'te `Sharpe marjı ≥0.10` ve
  `DSR ≥0.90` çift kapısından geçer.
- Seçilen TEST sepetinde kesin çıkış barı olmayan tek pozisyon bile
  `execution_safe=false` yapar ve benimsemeyi kapatır.
- Walk-forward sınırında t+1 çıkış fiyatı sızıntısını önlemek için bir frame
  eğitimden düşürülür.
- DSR, binlerce korelasyonlu ağırlık vektörünü bağımsız saymaz; benzersiz getiri
  yollarının korelasyon özdeğerlerinden etkin deneme sayısı hesaplar.
- Spearman IC bağlı değerlere ortalama rank verir; sabit faktörün IC'si 0 kabul edilir.

`backtest-experiment-search` geniş ve çoklu-denemeli bir keşif ekranıdır; yalnız
hipotez adayları üretir, `adopt=false` kalır. Bir aday taze validation/test+DSR
kampanyasında yeniden sınanmadan benimsenemez. Eski H7 taşıma/histeresis simülatörü,
pozisyonun giriş/stop/settlement durumunu aylar arasında korumadığı için emekliye
ayrılmıştır. `stop-cash-ab` ise üretimle aynı exact t+1/stop/PPF sleeve motorunu kullanır.

## Yeniden üretim sırası

```bash
cd backend
uv run python -m app.cli ingest-listings
uv run python -m app.cli ingest-prices --period 5y
uv run python -m app.cli repair-prices
uv run python -m app.cli calibrate
uv run python -m app.cli backtest
uv run python -m app.cli weight-ab   # yalnız kalibrasyon aday önerirse
```

Eski kayıtlar metodoloji sürümü nedeniyle otomatik olarak güncel API sonucuna
karışmaz. Getiriler TRY nominaldir; sonuçlar garanti performans değildir.
