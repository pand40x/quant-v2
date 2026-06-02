import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import SignalHealthBadge from '../SignalHealthBadge'

describe('SignalHealthBadge', () => {
  it('renders healthy band separately from strong', () => {
    render(
      <SignalHealthBadge
        health={{
          score: 70,
          label: 'healthy',
          components: {},
        }}
      />,
    )

    expect(screen.getByRole('button', { name: /Sağlık detayı: sağlıklı 70/i }))
      .toHaveTextContent('sağlıklı')
  })

  it('renders neutral health as caution and shows component scores as 0-100 values', () => {
    render(
      <SignalHealthBadge
        health={{
          score: 52,
          label: 'caution',
          components: {
            rel_strength_60d: 44,
            momentum_20d: 61,
            trend_quality: 58,
            drawdown_resilience: 49,
            volume_ratio: 72,
            low_volatility: 37,
          },
        }}
      />,
    )

    const button = screen.getByRole('button', { name: /Sağlık detayı: dikkat 52/i })
    expect(button).toHaveTextContent('dikkat')

    fireEvent.click(button)

    expect(screen.getByText('Trend kalitesi')).toBeInTheDocument()
    expect(screen.getByText('Düşüş dayanımı')).toBeInTheDocument()
    expect(screen.getByText('Hacim katılımı')).toBeInTheDocument()
    expect(screen.getAllByText('72')).toHaveLength(1)
    expect(screen.queryByText(/72\/100/)).not.toBeInTheDocument()
    expect(screen.queryByText(/7200%/)).not.toBeInTheDocument()
    expect(screen.queryByText(/72\.00×/)).not.toBeInTheDocument()
  })
})
