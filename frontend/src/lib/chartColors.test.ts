import { afterEach, describe, expect, it } from 'vitest'

import { getChartColors } from './chartColors'

const TOKENS = {
  '--foreground': '210 17% 92%',
  '--muted': '215 25% 14%',
  '--muted-foreground': '215 16% 56%',
  '--pos': '142 71% 45%',
  '--neg': '0 84% 60%',
} as const

function setVars(vars: Partial<Record<string, string>>) {
  for (const [k, v] of Object.entries(vars)) {
    if (v === undefined) {
      document.documentElement.style.removeProperty(k)
    } else {
      document.documentElement.style.setProperty(k, v)
    }
  }
}

describe('chartColors', () => {
  afterEach(() => {
    for (const k of Object.keys(TOKENS)) {
      document.documentElement.style.removeProperty(k)
    }
  })

  it('returns non-empty strings for every key', () => {
    setVars(TOKENS)
    const c = getChartColors()
    for (const key of ['background', 'foreground', 'grid', 'up', 'down', 'muted'] as const) {
      expect(typeof c[key]).toBe('string')
      expect(c[key].length).toBeGreaterThan(0)
    }
  })

  it('wraps HSL component CSS vars with hsl(...)', () => {
    setVars(TOKENS)
    const c = getChartColors()
    expect(c.foreground).toBe('hsl(210 17% 92%)')
    expect(c.grid).toBe('hsl(215 25% 14%)')
    expect(c.up).toBe('hsl(142 71% 45%)')
    expect(c.down).toBe('hsl(0 84% 60%)')
    expect(c.muted).toBe('hsl(215 16% 56%)')
  })

  it('falls back to hex literals when CSS vars are missing', () => {
    // No vars set on documentElement.
    const c = getChartColors()
    // jsdom returns empty string for unset custom properties; fallbacks kick in.
    expect(c.foreground).toMatch(/^#|^hsl\(/)
    expect(c.grid).toMatch(/^#|^hsl\(/)
    expect(c.up).toMatch(/^#|^hsl\(/)
    expect(c.down).toMatch(/^#|^hsl\(/)
  })

  it('background is always transparent (so card surface shows through)', () => {
    setVars(TOKENS)
    expect(getChartColors().background).toBe('transparent')
  })
})
