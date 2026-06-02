/**
 * Chart color tokens read at runtime from the same CSS variables that
 * Tailwind components consume in `frontend/src/index.css`. This keeps
 * the imperative `lightweight-charts` API in sync with the dark theme
 * without hardcoding hex literals.
 *
 * CSS variables hold HSL *components* (e.g. `215 32% 5%`) — wrapping
 * with `hsl(...)` yields a real color string that the chart API
 * accepts.
 */
export type ChartColors = {
  /** Chart canvas background. Transparent lets the card surface show through. */
  background: string
  /** Axis labels / text. */
  foreground: string
  /** Grid + axis border lines (subtle). */
  grid: string
  /** Positive bar / candle wick. */
  up: string
  /** Negative bar / candle wick. */
  down: string
  /** Soft secondary line color — used for benchmark series. */
  muted: string
}

const FALLBACK: ChartColors = {
  background: 'transparent',
  foreground: '#cbd5e1',
  grid: '#1c2330',
  up: '#22c55e',
  down: '#ef4444',
  muted: '#94a3b8',
}

function readVar(name: string): string {
  if (typeof window === 'undefined' || typeof document === 'undefined') return ''
  const val = getComputedStyle(document.documentElement).getPropertyValue(name)
  return val.trim()
}

function hslVar(name: string, fallback: string): string {
  const raw = readVar(name)
  if (!raw) return fallback
  return `hsl(${raw})`
}

/** Resolve chart colors from CSS variables. Safe to call repeatedly. */
export function getChartColors(): ChartColors {
  return {
    // Charts sit on top of card surfaces; transparent is intentional so
    // the surrounding bg gradient stays visible.
    background: 'transparent',
    foreground: hslVar('--foreground', FALLBACK.foreground),
    grid: hslVar('--muted', FALLBACK.grid),
    up: hslVar('--pos', FALLBACK.up),
    down: hslVar('--neg', FALLBACK.down),
    muted: hslVar('--muted-foreground', FALLBACK.muted),
  }
}
