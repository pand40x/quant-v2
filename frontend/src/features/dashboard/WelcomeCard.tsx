import { useState, useEffect } from 'react'

const STORAGE_KEY = 'bist-scanner-welcome-dismissed'

/** First-run primer shown above the dashboard. Teaches the score scale,
 * label semantics, and where to look for details — so a non-quant user
 * isn't dropped into a wall of numbers. Dismissible (per browser).
 */
export default function WelcomeCard() {
  const [dismissed, setDismissed] = useState(true)

  useEffect(() => {
    const v = localStorage.getItem(STORAGE_KEY)
    setDismissed(v === '1')
  }, [])

  function dismiss() {
    localStorage.setItem(STORAGE_KEY, '1')
    setDismissed(true)
  }

  if (dismissed) {
    return (
      <div className="border-b border-border bg-card/30 px-6 py-1.5">
        <button
          onClick={() => {
            localStorage.removeItem(STORAGE_KEY)
            setDismissed(false)
          }}
          className="font-mono text-[10px] text-muted-foreground/70 hover:text-accent"
        >
          ❓ Sayıları nasıl okumalıyım?
        </button>
      </div>
    )
  }

  return (
    <section className="border-b border-border bg-card/40 px-6 py-4">
      <div className="mb-3 flex items-baseline justify-between">
        <h2 className="font-mono text-sm font-semibold tracking-wide text-foreground">
          🎯 Bu sayfa nasıl okunmalı?
        </h2>
        <button
          onClick={dismiss}
          className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground hover:text-accent"
        >
          anladım, gizle ✕
        </button>
      </div>
      <div className="grid grid-cols-1 gap-3 font-mono text-[11px] leading-relaxed text-foreground/85 md:grid-cols-2 lg:grid-cols-4">
        <div className="rounded border-l-2 border-pos bg-pos/5 p-2.5">
          <div className="mb-1 font-semibold text-pos">1. Skor 0-100</div>
          <p>
            6 algoritmanın ortak puanı. <strong>75+ Çok güçlü</strong> · <strong>60-75 Güçlü</strong> · <strong>45-60 Orta</strong> · <strong>&lt;45 Zayıf</strong>. Yüksek = daha fazla sinyal aynı yönde.
          </p>
        </div>
        <div className="rounded border-l-2 border-pos-soft bg-pos-soft/5 p-2.5">
          <div className="mb-1 font-semibold text-pos-soft">2. Etiket</div>
          <p>
            <strong className="text-pos">STRONG BUY</strong> = yüksek conviction. <strong className="text-pos-soft">BUY</strong> = pozitif ama orta. <strong>HOLD</strong> = izle. <strong className="text-neg-soft">AVOID</strong> = uzak dur. Etiket veto kuralları ile düşürülebilir.
          </p>
        </div>
        <div className="rounded border-l-2 border-warn bg-warn/5 p-2.5">
          <div className="mb-1 font-semibold text-warn">3. Breakdown çubukları</div>
          <p>
            Her hissenin yanındaki 4 küçük dik çubuk: <strong>Momentum · Mean-Reversion · Volatilite · F-Score</strong>. Yeşilse o algoritma da onaylıyor, kırmızıysa çelişiyor.
          </p>
        </div>
        <div className="rounded border-l-2 border-accent bg-accent/5 p-2.5">
          <div className="mb-1 font-semibold text-accent">4. Detay için tıkla</div>
          <p>
            Sembole tıklayınca <strong>"Niye seçildi"</strong> hikâyesi, <strong>stop-loss/kâr-al</strong> seviyeleri ve <strong>önerilen pozisyon büyüklüğü</strong> açılır. Karar verirken sadece skora değil bu hikâyeye bak.
          </p>
        </div>
      </div>
      <p className="mt-3 font-mono text-[10px] leading-snug text-muted-foreground/80">
        💡 İpucu: Sinyaller geçmiş veriden türetilir; gelecek getiriyi garanti etmez.
        <strong className="text-foreground/70"> Backtest</strong> sekmesi stratejinin tarihsel performansını gösterir,
        <strong className="text-foreground/70"> Canlı Takip</strong> sekmesi ise verilen sinyallerin gerçek getirisini takip eder.
        Bu bir <em>yatırım tavsiyesi değildir</em>.
      </p>
    </section>
  )
}
