import { useState, useRef, useEffect } from 'react'
import { createPortal } from 'react-dom'
import { cn } from '@/lib/format'
import type { SignalHealth } from '@/lib/api'

const LABEL_CONFIG = {
  strong: {
    text: 'güçlü',
    classes: 'border-emerald-500/50 bg-emerald-500/10 text-emerald-400',
    dot: 'bg-emerald-400',
    desc: 'Göreli güç, momentum ve hacim yapısı sağlam.',
  },
  caution: {
    text: 'dikkat',
    classes: 'border-amber-500/50 bg-amber-500/10 text-amber-400',
    dot: 'bg-amber-400',
    desc: 'Bazı bileşenler zayıflama işareti veriyor.',
  },
  deteriorating: {
    text: 'zayıf',
    classes: 'border-red-500/50 bg-red-500/10 text-red-400',
    dot: 'bg-red-400',
    desc: 'Göreli güç, momentum veya hacim yapısı bozulmuş.',
  },
  unknown: {
    text: '?',
    classes: 'border-border bg-muted/30 text-muted-foreground',
    dot: 'bg-muted-foreground',
    desc: 'Sağlık skoru hesaplanamadı.',
  },
} as const

function fmtPct(v: number | null | undefined) {
  if (v == null) return '—'
  return (v >= 0 ? '+' : '') + (v * 100).toFixed(1) + '%'
}

function fmtRatio(v: number | null | undefined) {
  if (v == null) return '—'
  return v.toFixed(2) + '×'
}

interface Props {
  health: SignalHealth
}

export default function SignalHealthBadge({ health }: Props) {
  const [open, setOpen] = useState(false)
  const [pos, setPos] = useState({ top: 0, left: 0 })
  const btnRef = useRef<HTMLButtonElement>(null)
  const cfg = LABEL_CONFIG[health.label] ?? LABEL_CONFIG.unknown
  const scoreStr = typeof health.score === 'number' ? `${Math.round(health.score)}/100` : null
  const c = health.components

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
            <div className="flex justify-between">
              <span className="text-muted-foreground">Göreli güç 60g</span>
              <span className={c.rel_strength_60d != null && c.rel_strength_60d >= 0 ? 'text-emerald-400' : 'text-red-400'}>
                {fmtPct(c.rel_strength_60d)}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Momentum 20g</span>
              <span className={c.momentum_20d != null && c.momentum_20d >= 0 ? 'text-emerald-400' : 'text-red-400'}>
                {fmtPct(c.momentum_20d)}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Hacim oranı</span>
              <span className={c.volume_ratio != null && c.volume_ratio >= 1 ? 'text-emerald-400' : 'text-amber-400'}>
                {fmtRatio(c.volume_ratio)}
              </span>
            </div>
          </div>
        </div>,
        document.body,
      )}
    </>
  )
}
