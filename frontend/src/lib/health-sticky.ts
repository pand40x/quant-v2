/**
 * Sticky-3-day deteriorating confirmation — UI-side implementation.
 *
 * Validation winner: red=30 + sticky=3 → precision 60% (vs 29% single-day).
 * Backend stores only the current-day snapshot; sticky tracking is consumer concern.
 *
 * Strategy: first time we see 'deteriorating' for a symbol we record the date
 * in localStorage. If the label stays 'deteriorating' for ≥3 consecutive
 * calendar days the CTA fires. Any non-deteriorating day resets the clock.
 */

const PREFIX = 'health_det_start_'

function todayISO() {
  return new Date().toISOString().slice(0, 10)
}

function daysBetween(a: string, b: string) {
  return Math.floor((Date.parse(b) - Date.parse(a)) / 86_400_000)
}

/**
 * Call every time a symbol's health label is observed.
 * Returns `true` when the CTA should be shown (deteriorating ≥3 days).
 */
export function trackAndCheckDeteriorating(symbol: string, label: string): boolean {
  const key = PREFIX + symbol
  const today = todayISO()

  if (label !== 'deteriorating') {
    localStorage.removeItem(key)
    return false
  }

  const stored = localStorage.getItem(key)
  if (!stored) {
    localStorage.setItem(key, today)
    return false
  }

  return daysBetween(stored, today) >= 2
}
