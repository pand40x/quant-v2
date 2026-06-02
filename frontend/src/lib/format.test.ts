import { describe, expect, it } from 'vitest'

import { formatTryAmount, formatPct, labelColor, scoreColor } from './format'

describe('formatTryAmount', () => {
  it('formats integer with TR locale + ₺ prefix', () => {
    expect(formatTryAmount(124.30)).toBe('₺124,30')
    expect(formatTryAmount(1234.5)).toBe('₺1.234,50')
  })

  it('handles null gracefully', () => {
    expect(formatTryAmount(null)).toBe('—')
  })
})

describe('formatPct', () => {
  it('formats positive with + sign', () => {
    expect(formatPct(0.0241)).toBe('+2,41%')
  })

  it('formats negative with - sign', () => {
    expect(formatPct(-0.0055)).toBe('-0,55%')
  })

  it('handles null gracefully', () => {
    expect(formatPct(null)).toBe('—')
  })
})

describe('labelColor', () => {
  it('returns pos for STRONG_BUY/BUY', () => {
    expect(labelColor('STRONG_BUY')).toContain('pos')
    expect(labelColor('BUY')).toContain('pos')
  })

  it('returns muted for HOLD', () => {
    expect(labelColor('HOLD')).toContain('muted')
  })

  it('returns neg for AVOID', () => {
    expect(labelColor('AVOID')).toContain('neg')
  })
})

describe('scoreColor', () => {
  it('returns pos green for score >= 75', () => {
    expect(scoreColor(80)).toContain('pos')
  })

  it('returns muted for 45 <= score < 60', () => {
    expect(scoreColor(50)).toContain('muted')
  })

  it('returns neg for score < 45', () => {
    expect(scoreColor(30)).toContain('neg')
  })
})
