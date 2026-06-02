import { cn } from '@/lib/format'
import type { SignalRow } from '@/lib/api'

type Verdict = 'great' | 'good' | 'neutral' | 'warn' | 'bad'

type Interpretation = {
  verdict: Verdict
  badge: string
  plain: string
}

type FeatureRow = {
  label: string
  key: string
  format: (v: number) => string
  /** Maps a raw indicator value to a Turkish verdict + one-liner the user can act on. */
  interpret: (v: number) => Interpretation
  /** Cold technical reference, shown below the plain line in muted text. */
  detail: string
}

const FEATURES: FeatureRow[] = [
  {
    label: 'Momentum 12-1 (12 aylık kazanç)',
    key: 'mom_12_1',
    format: (v) => `${(v * 100).toFixed(1)}%`,
    interpret: (v) => {
      if (v >= 0.5) return { verdict: 'great', badge: 'Çok güçlü', plain: `12 ayda yaklaşık %${(v * 100).toFixed(0)} kazandırmış — emsallerin büyük çoğunluğundan üstün performans.` }
      if (v >= 0.2) return { verdict: 'good', badge: 'Güçlü', plain: `12 ayda %${(v * 100).toFixed(0)} kazandırmış — sağlıklı yukarı trend.` }
      if (v >= 0.0) return { verdict: 'neutral', badge: 'Yatay', plain: `12 ayda %${(v * 100).toFixed(0)} — zayıf da olsa pozitif eğilim.` }
      if (v >= -0.2) return { verdict: 'warn', badge: 'Zayıf', plain: `12 ayda %${(v * 100).toFixed(0)} kaybetmiş — trend aşağı.` }
      return { verdict: 'bad', badge: 'Çok zayıf', plain: `12 ayda %${(v * 100).toFixed(0)} kayıp — momentum sinyali tamamen negatif.` }
    },
    detail: '12 ay öncesinden 1 ay öncesine kümülatif getiri. Son 1 ay dışlanır (kısa-vadeli geri dönüş etkisi). Akademik: Jegadeesh & Titman 1993.',
  },
  {
    label: 'BIST100 içinde momentum sırası',
    key: 'mom_xs_rank',
    format: (v) => `${v.toFixed(0)} / 100`,
    interpret: (v) => {
      if (v >= 85) return { verdict: 'great', badge: 'İlk %15', plain: `Tüm BIST100 hisselerinin en güçlü momentum'una sahip ilk %${Math.round(100 - v)}'inde.` }
      if (v >= 65) return { verdict: 'good', badge: 'Üst dilim', plain: `Evrenin üst %${Math.round(100 - v)}'inde — ortalamadan belirgin güçlü.` }
      if (v >= 35) return { verdict: 'neutral', badge: 'Orta', plain: `Evrenin orta dilimde — özel bir momentum avantajı yok.` }
      if (v >= 15) return { verdict: 'warn', badge: 'Alt dilim', plain: `Evrenin alt %${Math.round(v)}'inde — momentum yönünden zayıf.` }
      return { verdict: 'bad', badge: 'En zayıflar', plain: `Evrenin en düşük momentum %${Math.round(v)}'inde — kaçınılması önerilir.` }
    },
    detail: 'Bu hissenin BIST100 evrenindeki yüzdelik sırası. Combine layer mutlak değer yerine bu sırayı kullanır (göreli güç).',
  },
  {
    label: 'RSI(14) — aşırı alım / aşırı satım',
    key: 'rsi',
    format: (v) => v.toFixed(0),
    interpret: (v) => {
      if (v < 25) return { verdict: 'great', badge: 'Aşırı satılmış', plain: `RSI=${v.toFixed(0)} — klasik aşırı satım bölgesi. Mean-reversion için iyi alım fırsatı sinyali.` }
      if (v < 40) return { verdict: 'good', badge: 'Satılmış', plain: `RSI=${v.toFixed(0)} — düşük seviye, geri dönüş olasılığı.` }
      if (v <= 60) return { verdict: 'neutral', badge: 'Dengeli', plain: `RSI=${v.toFixed(0)} — sağlıklı bant, aşırı alım/satım yok.` }
      if (v <= 75) return { verdict: 'warn', badge: 'Sıcak', plain: `RSI=${v.toFixed(0)} — yüksek bölge, kısa vadede dinlenme görülebilir.` }
      return { verdict: 'bad', badge: 'Aşırı alınmış', plain: `RSI=${v.toFixed(0)} — klasik aşırı alım, kısa vadeli düzeltme riski yüksek.` }
    },
    detail: 'Wilder smoothing ile Göreli Güç Endeksi (0–100). Klasik: >70 aşırı alım, <30 aşırı satım.',
  },
  {
    label: 'Z-skoru (son 20 günün anormalliği)',
    key: 'zscore_20d_cum',
    format: (v) => v.toFixed(2),
    interpret: (v) => {
      if (v <= -2) return { verdict: 'great', badge: 'Aşırı düşüş', plain: `Son 20 gün, geçmişin %95 dışında bir düşüş yaşadı — sert mean-reversion fırsatı.` }
      if (v <= -1) return { verdict: 'good', badge: 'Olağandışı düşüş', plain: `Son 20 gün, normalden belirgin düşük getirili — geri dönüş olasılığı arttı.` }
      if (v >= 2) return { verdict: 'bad', badge: 'Aşırı yükseliş', plain: `Son 20 gün anormal yüksek getirili — kısa vadeli geri çekilme riski yüksek.` }
      if (v >= 1) return { verdict: 'warn', badge: 'Olağandışı yükseliş', plain: `Son 20 gün normalden belirgin güçlü — moderate düzeltme olasılığı.` }
      return { verdict: 'neutral', badge: 'Normal', plain: `Son 20 gün geçmiş dağılımın içinde — özel bir anormallik yok.` }
    },
    detail: 'Son 20 günün kümülatif getirisinin, 60 günlük rolling dağılımına göre Z-skoru. ±1.5 üstü olağandışılık.',
  },
  {
    label: 'Günlük oynaklık (ATR/fiyat)',
    key: 'atr_pct',
    format: (v) => `${(v * 100).toFixed(2)}%`,
    interpret: (v) => {
      if (v < 0.025) return { verdict: 'great', badge: 'Düşük vol', plain: `Günlük ~%${(v * 100).toFixed(1)} hareket — sakin, pozisyonu rahat tutabilirsin.` }
      if (v < 0.045) return { verdict: 'good', badge: 'Normal', plain: `Günlük ~%${(v * 100).toFixed(1)} hareket — tipik BIST hissesi seviyesi.` }
      if (v < 0.06) return { verdict: 'neutral', badge: 'Yüksek', plain: `Günlük ~%${(v * 100).toFixed(1)} hareket — pozisyon büyüklüğünü küçük tut.` }
      if (v < 0.08) return { verdict: 'warn', badge: 'Çok yüksek', plain: `Günlük ~%${(v * 100).toFixed(1)} hareket — riskli, küçük pozisyon + geniş stop.` }
      return { verdict: 'bad', badge: 'Tehlikeli', plain: `Günlük ~%${(v * 100).toFixed(1)} hareket — manipülasyon/halt riski, kaçınılması önerilir.` }
    },
    detail: '14 günlük Average True Range / kapanış fiyatı. Yatırımcı için günlük tipik dalgalanma yüzdesi.',
  },
  {
    label: 'Önerilen stop-loss seviyesi',
    key: 'stop_loss',
    format: (v) => `₺${v.toFixed(2)}`,
    interpret: () => ({
      verdict: 'neutral',
      badge: 'Risk yönetimi',
      plain: `Bu fiyatın altına düşerse, normal volatilitenin çok ötesinde bir hareket var demektir → pozisyonu kapat. Günlük hareketlerin ~%95'ini hesaba katar.`,
    }),
    detail: 'Son kapanış − 2.5×ATR. Günlük tipik dalgalanmaların ~2.5 standart sapması — alttan geçilirse trend bozulmuş demektir.',
  },
  {
    label: 'Önerilen kâr alma seviyesi',
    key: 'take_profit',
    format: (v) => `₺${v.toFixed(2)}`,
    interpret: () => ({
      verdict: 'neutral',
      badge: 'Kâr planı',
      plain: `Bu seviyeye ulaşırsa pozisyonun %50'sini kapat, kalanını trailing stop ile koru. Asimetrik R:R (2.5 stop / 4 hedef) momentum + kalite ekranlarının kazandıran azınlığına ağırlık verir.`,
    }),
    detail: 'Son kapanış + 4.0×ATR. Stop-loss ile birlikte ~1:1.6 risk/getiri oranı oluşturur (35-45% hit-rate stratejilerinin matematiksel sweet-spot\'u).',
  },
  {
    label: 'Piotroski F-Score — bilanço sağlığı',
    key: 'fscore',
    format: (v) => `${Math.round(v)} / 9`,
    interpret: (v) => {
      if (v >= 8) return { verdict: 'great', badge: 'Çok sağlam', plain: `${Math.round(v)}/9 — kârlılık, borç yönetimi ve verimlilik kriterlerinin neredeyse tümü olumlu.` }
      if (v >= 7) return { verdict: 'good', badge: 'Sağlam', plain: `${Math.round(v)}/9 — kalite eşiğinin üstünde (akademik: F≥7 üstünlüğü kanıtlanmış).` }
      if (v >= 5) return { verdict: 'neutral', badge: 'Orta', plain: `${Math.round(v)}/9 — ortalama bilanço, ne özel kalite ne risk işareti.` }
      if (v >= 3) return { verdict: 'warn', badge: 'Zayıf', plain: `${Math.round(v)}/9 — bilanço göstergeleri yetersiz, dikkat.` }
      return { verdict: 'bad', badge: 'Çok zayıf', plain: `${Math.round(v)}/9 — bilanço kriterlerinin çoğu olumsuz, kaçınılması önerilir.` }
    },
    detail: 'Piotroski (2000) 9-puan kalite ekranı: kârlılık (4 puan) + kaldıraç (3 puan) + verimlilik (2 puan).',
  },
]

const VERDICT_CLASSES: Record<Verdict, string> = {
  great: 'bg-pos/15 text-pos border-pos/40',
  good: 'bg-pos-soft/15 text-pos-soft border-pos-soft/40',
  neutral: 'bg-muted/40 text-muted-foreground border-border',
  warn: 'bg-warn/15 text-warn border-warn/40',
  bad: 'bg-neg/15 text-neg-soft border-neg/40',
}

export default function TechnicalDetailTab({ signal }: { signal: SignalRow }) {
  const f = signal.features

  return (
    <div className="rounded border border-border bg-card p-4">
      <div className="mb-4 flex items-baseline justify-between">
        <h3 className="font-mono text-xs uppercase tracking-widest text-muted-foreground">
          İndikatör Yorumu — Şu Andaki Durum
        </h3>
        <span className="font-mono text-[10px] text-muted-foreground">
          Regime: <strong className="text-foreground">{signal.regime}</strong>
        </span>
      </div>

      <div className="space-y-3">
        {FEATURES.map((row) => {
          const value = f[row.key]
          const hasValue = value !== undefined && value !== null
          if (!hasValue) {
            return (
              <div key={row.key} className="rounded border border-border/40 bg-background/50 p-3">
                <div className="flex items-baseline justify-between gap-3">
                  <span className="font-mono text-xs text-foreground">{row.label}</span>
                  <span className="font-mono text-xs text-muted-foreground">veri yok</span>
                </div>
              </div>
            )
          }
          const interp = row.interpret(value)
          return (
            <div key={row.key} className="rounded border border-border bg-background/50 p-3">
              <div className="mb-1.5 flex items-baseline justify-between gap-3 flex-wrap">
                <span className="font-mono text-xs font-semibold text-foreground">{row.label}</span>
                <div className="flex items-baseline gap-2">
                  <span className="font-mono text-sm tabular text-foreground">
                    {row.format(value)}
                  </span>
                  <span
                    className={cn(
                      'rounded border px-1.5 py-0.5 font-mono text-[9px] uppercase tracking-wider',
                      VERDICT_CLASSES[interp.verdict]
                    )}
                  >
                    {interp.badge}
                  </span>
                </div>
              </div>
              <p className="font-mono text-[11px] leading-relaxed text-foreground/80">
                {interp.plain}
              </p>
              <p className="mt-1 font-mono text-[9px] leading-snug text-muted-foreground/70">
                {row.detail}
              </p>
            </div>
          )
        })}
      </div>

      <div className="mt-4 rounded border-l-2 border-accent bg-accent/5 p-3 font-mono text-[10px] leading-snug text-foreground">
        <strong className="text-accent">Önemli:</strong> Bu skorlama bir izleme aracıdır,
        yatırım tavsiyesi değildir. Sinyaller geçmiş veriden türetilir; gelecek getiriyi
        garanti etmez. Tüm kararlar kendi sorumluluğundadır.
      </div>
    </div>
  )
}
