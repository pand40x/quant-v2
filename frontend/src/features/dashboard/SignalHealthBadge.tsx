import { useState, useRef, useEffect } from 'react'
import { createPortal } from 'react-dom'
import { cn } from '@/lib/format'
import type { SignalHealth } from '@/lib/api'

const LABEL_CONFIG = {
  strong: {
    text: 'güçlü',
    classes: 'border-emerald-500/50 bg-emerald-500/10 text-emerald-400',
    dot: 'bg-emerald-400',
    desc: '6 bileşenli pozisyon sağlığı güçlü.',
  },
  healthy: {
    text: 'sağlıklı',
    classes: 'border-lime-500/45 bg-lime-500/10 text-lime-300',
    dot: 'bg-lime-300',
    desc: 'Pozisyon taşınabilir; yapı iyi ama güçlü bantta değil.',
  },
  caution: {
    text: 'dikkat',
    classes: 'border-amber-500/50 bg-amber-500/10 text-amber-400',
    dot: 'bg-amber-400',
    desc: 'Sağlık skoru orta bantta; bileşenleri kontrol et.',
  },
  deteriorating: {
    text: 'zayıf',
    classes: 'border-red-500/50 bg-red-500/10 text-red-400',
    dot: 'bg-red-400',
    desc: 'Pozisyon sağlığı zayıf; bozulma riski yüksek.',
  },
  unknown: {
    text: '?',
    classes: 'border-border bg-muted/30 text-muted-foreground',
    dot: 'bg-muted-foreground',
    desc: 'Sağlık skoru hesaplanamadı.',
  },
} as const

function fmtScore(v: number | null | undefined) {
  if (v == null) return '—'
  return String(Math.round(v))
}

function scoreTone(v: number | null | undefined) {
  if (v == null) return 'text-muted-foreground'
  if (v >= 80) return 'text-emerald-400'
  if (v >= 60) return 'text-lime-300'
  if (v < 35) return 'text-red-400'
  return 'text-amber-400'
}

interface Props {
  health: SignalHealth
}

export default function SignalHealthBadge({ health }: Props) {
  const [open, setOpen] = useState(false)
  const [pos, setPos] = useState({ top: 0, left: 0 })
  const btnRef = useRef<HTMLButtonElement>(null)
  const cfg = LABEL_CONFIG[health.label] ?? LABEL_CONFIG.unknown
  const scoreStr = typeof health.score === 'number' ? String(Math.round(health.score)) : null
  const c = health.components
  const rows = [
    ['Göreli güç 60g', c.rel_strength_60d],
    ['Momentum 20g', c.momentum_20d],
    ['Trend kalitesi', c.trend_quality],
    ['Düşüş dayanımı', c.drawdown_resilience],
    ['Hacim katılımı', c.volume_ratio],
    ['Düşük oynaklık', c.low_volatility],
  ] as const

  function toggle(e: React.MouseEvent) {
    e.stopPropagation()
    if (!open && btnRef.current) {
      const r = btnRef.current.getBoundingClientRect()
      setPos({ top: r.bottom + window.scrollY + 6, left: r.left + window.scrollX + r.width / 2 })
    }
    setOpen((v) => !v)
  }

  useEffect(() => {
    if (!open) return
    function onOutside(e: MouseEvent) {
      if (btnRef.current && !btnRef.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onOutside)
    return () => document.removeEventListener('mousedown', onOutside)
  }, [open])

  return (
    <>
      <button
        ref={btnRef}
        type="button"
        onClick={toggle}
        className={cn(
          'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider cursor-pointer',
          cfg.classes,
        )}
        aria-expanded={open}
        aria-label={`Sağlık detayı: ${cfg.text}${scoreStr ? ` ${scoreStr}` : ''}`}
      >
        <span className={cn('h-1.5 w-1.5 rounded-full shrink-0', cfg.dot)} aria-hidden />
        {cfg.text}
        {scoreStr && <span className="opacity-70 normal-case tracking-normal">({scoreStr})</span>}
      </button>

      {open && createPortal(
        <div
          role="tooltip"
          style={{ position: 'absolute', top: pos.top, left: pos.left, transform: 'translateX(-50%)' }}
          className="z-[9999] w-52 rounded border border-border bg-card px-3 py-2 font-mono text-[10px] leading-snug text-foreground shadow-xl"
          onMouseDown={(e) => e.stopPropagation()}
          onClick={(e) => e.stopPropagation()}
        >
          <p className="font-semibold mb-1">{cfg.desc}</p>
          <p className="text-muted-foreground mb-1.5">
            Skor: <span className="text-foreground">{scoreStr ?? '—'}</span>
          </p>
          <div className="space-y-0.5">
            {rows.map(([label, value]) => (
              <div key={label} className="flex justify-between gap-3">
                <span className="text-muted-foreground">{label}</span>
                <span className={scoreTone(value)}>{fmtScore(value)}</span>
              </div>
            ))}
          </div>
        </div>,
        document.body,
      )}
    </>
  )
}
