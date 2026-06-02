import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import FilterBar from '../FilterBar'

function noop<T>(_: T) {
  /* */
}

describe('FilterBar a11y', () => {
  it('reflects active label as aria-pressed=true and others as false', () => {
    render(
      <FilterBar
        minScore={0}
        label="BUY"
        watchlistOnly={false}
        onMinScoreChange={noop}
        onLabelChange={noop}
        onWatchlistOnlyChange={noop}
      />
    )

    const allBtn = screen.getByRole('button', { name: 'TÜMÜ' })
    const buyBtn = screen.getByRole('button', { name: 'AL' })
    const strongBuyBtn = screen.getByRole('button', { name: 'GÜÇLÜ AL' })

    expect(allBtn).toHaveAttribute('aria-pressed', 'false')
    expect(buyBtn).toHaveAttribute('aria-pressed', 'true')
    expect(strongBuyBtn).toHaveAttribute('aria-pressed', 'false')
  })

  it('all-label button is pressed when label=null', () => {
    render(
      <FilterBar
        minScore={0}
        label={null}
        watchlistOnly={false}
        onMinScoreChange={noop}
        onLabelChange={noop}
        onWatchlistOnlyChange={noop}
      />
    )
    expect(screen.getByRole('button', { name: 'TÜMÜ' })).toHaveAttribute(
      'aria-pressed',
      'true'
    )
  })

  it('watchlist toggle reflects aria-pressed state', () => {
    const onWatchlist = vi.fn()
    const { rerender } = render(
      <FilterBar
        minScore={0}
        label={null}
        watchlistOnly={false}
        onMinScoreChange={noop}
        onLabelChange={noop}
        onWatchlistOnlyChange={onWatchlist}
      />
    )
    const watchBtn = screen.getByRole('button', { name: /İZLEME LİSTESİ/i })
    expect(watchBtn).toHaveAttribute('aria-pressed', 'false')

    fireEvent.click(watchBtn)
    expect(onWatchlist).toHaveBeenCalledWith(true)

    rerender(
      <FilterBar
        minScore={0}
        label={null}
        watchlistOnly={true}
        onMinScoreChange={noop}
        onLabelChange={noop}
        onWatchlistOnlyChange={onWatchlist}
      />
    )
    expect(screen.getByRole('button', { name: /İZLEME LİSTESİ/i })).toHaveAttribute(
      'aria-pressed',
      'true'
    )
  })
})
