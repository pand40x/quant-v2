import type { ClassValue } from 'clsx'

import { cn } from './utils'

export function formatTryAmount(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  const fmt = new Intl.NumberFormat('tr-TR', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })
  return `₺${fmt.format(v)}`
}

export function formatPct(
  v: number | null | undefined,
  withSign = true,
  digits = 2,
): string {
  if (v === null || v === undefined) return '—'
  const pct = v * 100
  const sign = withSign && pct > 0 ? '+' : pct < 0 ? '-' : ''
  const fmt = new Intl.NumberFormat('tr-TR', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
  return `${sign}${fmt.format(Math.abs(pct))}%`
}

export function formatNumber(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined) return '—'
  return new Intl.NumberFormat('tr-TR', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(v)
}

export type Label = 'STRONG_BUY' | 'BUY' | 'HOLD' | 'AVOID'

export function labelColor(label: Label): ClassValue {
  switch (label) {
    case 'STRONG_BUY':
      return 'bg-pos/15 text-pos'
    case 'BUY':
      return 'bg-pos-soft/15 text-pos-soft'
    case 'HOLD':
      return 'bg-muted text-muted-foreground'
    case 'AVOID':
      return 'bg-neg/15 text-neg-soft'
  }
}

export function scoreColor(score: number): ClassValue {
  if (score >= 75) return 'text-pos'
  if (score >= 60) return 'text-pos-soft'
  if (score >= 45) return 'text-muted-foreground'
  return 'text-neg-soft'
}

export function formatAgeTr(tsIso: string, now: Date = new Date()): string {
  const ms = now.getTime() - new Date(tsIso).getTime()
  if (ms < 0) return 'gelecekteki'
  const minutes = Math.floor(ms / 60_000)
  if (minutes < 60) return `${minutes} dakika`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} saat`
  const days = Math.floor(hours / 24)
  const remHours = hours % 24
  return remHours === 0 ? `${days} gün` : `${days} gün ${remHours} saat`
}

export { cn }
