# Session Memory — 2026-06-03

Bu dosya Codex oturumundan Claude'a kısa devir notudur. Uzun anlatı değil,
sonraki ajanların yanlış yöne sapmaması için karar hafızasıdır.

## Repo Kimliği

- Aktif repo: `/Users/ppp/quant-v2`
- Bu repo kullanıcının **v2 / ikinci build** hattıdır.
- Eski v1 repo: `/Users/ppp/Desktop/bist-quant-scanner`
- 2026-06-03 UI polish commit'i main'e merge edildi:
  `49d9706 refactor: polish monitor ui and health signals`

## v1 vs v2 Backtest Kıyas Hafızası

Kullanıcı "hangisi BIST'i daha iyi yeniyor?" diye sordu. Çalıştırılan kıyas:

- Dönem: `2023-05-26 -> 2026-05-04`
- Rebalance: aylık
- Top-N: 8
- Komisyon: 0
- Slippage: 10 bps
- Sizing: equal-weight

Sonuç:

| Motor | CAGR | Toplam Getiri | BIST100 CAGR | BIST'e karşı yıllık fark |
|---|---:|---:|---:|---:|
| v1 eski repo | 55.5% | +262.3% | 47.5% | +8.0 puan |
| v2 yeni repo | 83.3% | +493.5% | 47.5% | +35.7 puan |

Karar: **v2 algoritması daha iyi.** v1'e dönmek için sayı yok.

Metodoloji uyarısı: v1'in kendi backtest motoru benchmark olarak BIST100
buy-and-hold değil, "eşit ağırlıklı evren" kullanıyor. Kıyas yapılırken bu
mutlaka söylenmeli. v1 kendi eşit ağırlıklı evren benchmark'unu sadece yaklaşık
+2.5 puan CAGR ile geçiyor.

## Monitor UI Kararları

- MarketPulse artık ayrı büyük hero değil; header içinde küçük `MP` chip.
- Header versiyonu `v2`.
- Header'da `momentum_breakout` metni görünmez.
- Sayfa altındaki combiner/weights/labels/eğitim amaçlı footer bandı kaldırıldı.
- Signal Tower kartlarında:
  - Ticker yanındaki dot kaldırıldı.
  - Combined score ticker'ın solunda.
  - Sağlık chip'i kartın sağında.
  - Sağlık chip'i `güçlü(83)` gibi görünür; `/100` yazılmaz.
  - Fiyat satırında ana fiyat baskın.
  - `1g` canlı değişim ayrı tonal chip olarak fiyatın altında/bitişiğinde belirgin.
  - `5g` ve `1ay` sabit ölçülü badge; kart yüksekliği kaymasını azaltmak için.
  - Günlük fiyat barında "önceki" ve "şimdi" ibareleri yok; fiyatlar barın
    sol/sağ ucunda.
  - Bar altındaki narrative metin muted bilgi bandı içinde.
- Sağ sidebar/selected pick panelinde Trade Setup üstündeki seçili-hisse hero
  özeti kaldırıldı; panel doğrudan Trade Setup ile başlar.

## Hisse Detay Kararları

- Ticker hover tooltip'i istenmedi; kaldırıldı.
- Şirket tam unvanı hisse detay sayfasında ticker'ın altında görünür.
- Backend `company_name` yfinance `longName || displayName || shortName`
  kaynaklarından gelir.
- Bu veri `/api/picks` ve `/api/scanner` satırlarına eklenir.

## Sağlık Skoru Kararları

Sağlık skoru artık dört bantlı:

- `80-100`: güçlü
- `60-79`: sağlıklı
- `35-59`: dikkat
- `0-34`: zayıf

Önemli: 70 artık "güçlü" değil, "sağlıklı". Kullanıcı özellikle 70'te güçlü
demesini mantıksız buldu.

## Çalıştırma Hafızası

- Kullanıcı local'i açık tutmayı istedi.
- Çalışma sırasında kullanılan backend portu: `8011`.
- Kullanıcının gördüğü frontend portu çoğunlukla `5173`.
- `5175` geçmişte `/Users/ppp/quant-v2` ana worktree'den çalışan ayrı Vite
  instance'ıydı; `5173` Codex worktree'den çalışıyordu. Portlar farklı klasör
  gösterebilir, bu yüzden UI farklarında önce process cwd kontrol edilmeli.

## Dikkat

- `~/quant-v2` içinde 2026-06-03 itibarıyla v2 UI commit'i main'e merge edildi.
- Aynı anda daha eski 5175 yerel değişiklikleri de vardı; bunlar kullanıcı
  değişikliği kabul edilip ezilmedi. İleride git status kirli görünürse önce
  dosyaların kullanıcının/önceki local'in işi olup olmadığını kontrol et.
