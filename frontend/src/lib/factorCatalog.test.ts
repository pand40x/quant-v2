import { describe, expect, it } from 'vitest'

import { SCORING_FACTORS, SCORING_WEIGHT_DENOM, SCORING_WEIGHTS } from './factorCatalog'

describe('factor catalog mirrors the production formula contract', () => {
  it('keeps the six audited backend weights and denominator', () => {
    expect(SCORING_WEIGHTS).toEqual({
      momentum_12_1: 0.3305,
      trend_leaders: 0.1226,
      fifty_two_week: 0.2073,
      sector_rotation_short: 0.2646,
      relative_breakout_vs_index: 0.0281,
      residual_momentum: 0.0769,
    })
    expect(SCORING_WEIGHT_DENOM).toBeCloseTo(1.03, 12)
  })

  it('does not resurrect the removed fifty-two-week RVOL hard gate', () => {
    const factor = SCORING_FACTORS.find((item) => item.key === 'fifty_two_week')
    expect(factor?.gates.some((gate) => gate.feature === 'rvol_5d')).toBe(false)
  })
})
