import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import Sparkline from '../Sparkline'

describe('Sparkline', () => {
  it('renders an SVG with a polyline for given data points', () => {
    const { container } = render(<Sparkline values={[100, 102, 99, 105, 103, 107]} />)
    const svg = container.querySelector('svg')
    expect(svg).toBeInTheDocument()
    const path = container.querySelector('path')
    expect(path).toBeInTheDocument()
    expect(path?.getAttribute('d')).toMatch(/^M /)
  })

  it('returns null for empty values', () => {
    const { container } = render(<Sparkline values={[]} />)
    expect(container.querySelector('svg')).not.toBeInTheDocument()
  })

  it('uses positive color when last >= first', () => {
    const { container } = render(<Sparkline values={[100, 110]} />)
    const path = container.querySelector('path')
    expect(path?.getAttribute('stroke')).toMatch(/22c55e|--pos|#22c55e/i)
  })

  it('uses negative color when last < first', () => {
    const { container } = render(<Sparkline values={[110, 100]} />)
    const path = container.querySelector('path')
    expect(path?.getAttribute('stroke')).toMatch(/ef4444|--neg|#ef4444/i)
  })
})
