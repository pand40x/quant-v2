/**
 * Shared helpers for monitor-style UI surfaces (/monitor + /stocks/$symbol
 * and any future page that adopts the same look).
 *
 * Keep these decoupled from React components — they are pure utility
 * functions + a single localStorage-backed theme hook. Component-level
 * shared chrome (top bar, refresh button, etc.) lives in
 * components/MonitorChrome.tsx.
 */

import { useEffect, useState } from 'react'

import { formatPct } from './format'
import type { Label, Regime } from './api'

/* ─────────────────────────────────────────────────────────────────────────
   THEME
   ───────────────────────────────────────────────────────────────────────── */

export type Theme = 'light' | 'dark'
const THEME_KEY = 'bist-monitor-theme'

/** localStorage-backed theme toggle. Applies the chosen theme to the
 * document root via `data-theme="light"` (or default dark when absent).
 * Returns the current theme value and a toggle function. */
export function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(() => {
    if (typeof window === 'undefined') return 'dark'
    const stored = window.localStorage.getItem(THEME_KEY) as Theme | null
    return stored ?? 'dark'
  })
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    window.localStorage.setItem(THEME_KEY, theme)
  }, [theme])
  const toggle = () => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))
  return [theme, toggle]
}

/* ─────────────────────────────────────────────────────────────────────────
   LABEL SEVERITY
   ───────────────────────────────────────────────────────────────────────── */

export interface LabelSeverity {
  dot: string
  chip: string
  emoji: string
  /** Text color for the headline score number — keeps the same hue
   * across emoji, label chip and score so the eye doesn't have to
   * reconcile competing color signals. */
  scoreText: string
  /** Turkish single-word label used wherever the English enum would
   * be confusing for non-quant readers (cards, scanner table). */
  tr: string
}

export function labelSeverity(label: Label): LabelSeverity {
  switch (label) {
    case 'STRONG_BUY':
      return {
        dot: 'bg-pos',
        chip: 'bg-pos/15 text-pos border-pos/30',
        emoji: '🟢',
        scoreText: 'text-pos',
        tr: 'GÜÇLÜ AL',
      }
    case 'BUY':
      return {
        dot: 'bg-pos-soft',
        chip: 'bg-pos-soft/20 text-pos border-pos/20',
        emoji: '🟢',
        scoreText: 'text-pos-soft',
        tr: 'AL',
      }
    case 'HOLD':
      return {
        dot: 'bg-warn',
        chip: 'bg-warn/15 text-warn border-warn/30',
        emoji: '🟡',
        scoreText: 'text-warn',
        tr: 'TUT',
      }
    case 'AVOID':
      return {
        dot: 'bg-neg',
        chip: 'bg-neg/15 text-neg border-neg/30',
        emoji: '🔴',
        scoreText: 'text-neg',
        tr: 'UZAK DUR',
      }
  }
}

/* ─────────────────────────────────────────────────────────────────────────
   REGIME DESCRIPTOR
   Hardcoded copy because the regime-driven veto rules in
   backend/app/modules/pipeline/runner.py are stable invariants of the
   production strategy.
   ───────────────────────────────────────────────────────────────────────── */

export function regimeDescriptor(regime: Regime): {
  word: string
  chip: string
  hint: string
} {
  switch (regime) {
    case 'BULL':
      return {
        word: 'Boğa',
        chip: 'border-pos/40 bg-pos/10 text-pos',
        hint: 'Endeks trendi pozitif — momentum sinyalleri çalışıyor, tavan uygulanmaz.',
      }
    case 'BEAR':
      return {
        word: 'Ayı',
        chip: 'border-warn/40 bg-warn/10 text-warn',
        hint: 'BIST100 200 günlük ortalamasının altında — birleşik skor tavanı 49,99.',
      }
    case 'PANIC':
      return {
        word: 'Panik',
        chip: 'border-neg/40 bg-neg/10 text-neg',
        hint: 'BIST100 60g ATR/fiyat > %4 veya USDTRY 20g vol > %2,5 — skor tavanı 40 (AVOID).',
      }
    case 'UNKNOWN':
    default:
      return {
        word: 'Belirsiz',
        chip: 'border-border bg-muted/20 text-muted-foreground',
        hint: 'BIST100 verisi 200 bardan az — rejim sınıflanamadı; yalnız hisse-volatilite kuralları uygulanır.',
      }
  }
}

/* ─────────────────────────────────────────────────────────────────────────
   RETURN VALUE FORMATTING
   Distinguish exactly-zero returns (suspicious / flat day) from real
   percentage moves so the eye doesn't confuse "0,00%" with missing data.
   ───────────────────────────────────────────────────────────────────────── */

export function formatReturnDisplay(
  v: number | null | undefined,
  digits = 2,
): string {
  if (v === null || v === undefined) return '—'
  if (v === 0) return 'flat'
  return formatPct(v, true, digits)
}

export function returnTooltip(
  v: number | null | undefined,
  period: string,
): string | undefined {
  if (v === null || v === undefined) return `${period}: veri yok`
  if (v === 0) {
    return `${period}: 0,00% — son iki kapanış literally aynı. Olası nedenler: düz işlem günü, düşük hacim, veya veri tekrarı.`
  }
  return undefined
}

/** Tailwind text-color class for a directional value. Used for daily /
 * weekly / monthly returns throughout the monitor surfaces. */
export function returnTone(v: number | null | undefined): string {
  if (v === null || v === undefined) return 'text-muted-foreground'
  if (v > 0) return 'text-pos'
  if (v < 0) return 'text-neg'
  return 'text-muted-foreground'
}
