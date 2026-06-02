import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import BreakdownBar from '../BreakdownBar'

describe('BreakdownBar', () => {
  it('renders 5 segments', () => {
    const { container } = render(<BreakdownBar scores={[90, 80, 70, 60, 50]} />)
    const segments = container.querySelectorAll('div[data-segment]')
    expect(segments.length).toBe(5)
  })

  it('colors segments green when score >= 70', () => {
    const { container } = render(<BreakdownBar scores={[90, 85, 75]} />)
    const segments = container.querySelectorAll('div[data-segment]')
    segments.forEach((seg) => {
      expect(seg.className).toMatch(/bg-pos/)
    })
  })

  it('colors segments yellow when 50 <= score < 70', () => {
    const { container } = render(<BreakdownBar scores={[60, 55, 50]} />)
    const segments = container.querySelectorAll('div[data-segment]')
    segments.forEach((seg) => {
      expect(seg.className).toMatch(/bg-warn|warn/)
    })
  })

  it('colors segments red when score < 50', () => {
    const { container } = render(<BreakdownBar scores={[40, 30, 20]} />)
    const segments = container.querySelectorAll('div[data-segment]')
    segments.forEach((seg) => {
      expect(seg.className).toMatch(/bg-neg|neg/)
    })
  })
})
