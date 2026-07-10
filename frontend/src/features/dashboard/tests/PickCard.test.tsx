import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { describe, expect, it, vi } from 'vitest'
import type { ReactElement } from 'react'

vi.mock('@tanstack/react-router', () => ({
  Link: ({ children, ...props }: any) => {
    const { activeProps: _activeProps, params: _params, ...rest } = props
    return <a {...rest}>{children}</a>
  },
}))

import PickCard from '../PickCard'
import type { SignalRow } from '@/lib/api'

function wrap(ui: ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>)
}

const garan: SignalRow = {
  symbol: 'GARAN',
  combined_score: 87,
  label: 'STRONG_BUY',
  last_price: 124.30,
  stop_loss: 116.80,
  take_profit: null,
  exit_reason: null,
  scores: { momentum: 92, mean_rev: 54, vol_filter: 88, fscore: 89 },
  features: { mom_12_1: 0.25, rsi: 58, atr_pct: 4.5, fscore_points: 8 },
  veto_reasons: [],
  regime: 'BULL',
  sector: 'Banka',
  return_1d: 0.024,
  return_5d: 0.082,
  return_1m: 0.146,
  suggested_position_pct: null,
}

describe('PickCard', () => {
  it('renders symbol, score, and label', () => {
    wrap(<PickCard pick={garan} />)
    expect(screen.getByText('GARAN')).toBeInTheDocument()
    expect(screen.getByText('87')).toBeInTheDocument()
    // STRONG_BUY → "GÜÇLÜ AL" (Turkish label)
    expect(screen.getByText(/GÜÇLÜ AL/i)).toBeInTheDocument()
  })

  it('renders formatted price', () => {
    wrap(<PickCard pick={garan} />)
    expect(screen.getByText(/124,30/)).toBeInTheDocument()
  })

  it('renders algorithm badges for non-zero score sub-algos', () => {
    wrap(<PickCard pick={garan} />)
    expect(screen.getByText(/MOM/)).toBeInTheDocument()
    expect(screen.getByText(/VOL/)).toBeInTheDocument()
  })

  it('renders sector + 1d return + narrative summary', () => {
    wrap(<PickCard pick={garan} />)
    expect(screen.getByText('Banka')).toBeInTheDocument()
    // "1d" → Turkish "bugün"
    expect(screen.getByText(/bugün/i)).toBeInTheDocument()
    expect(screen.getByText(/2,40%/)).toBeInTheDocument()
    // Narrative now mentions "bilanço sağlam" (fscore 8/9 >= 7) and "Yıllık +X% trend" (mom 25%)
    expect(screen.getByText(/bilanço sağlam|trend/i)).toBeInTheDocument()
  })

  it('exposes a meaningful aria-label on the link', () => {
    const { container } = wrap(<PickCard pick={garan} />)
    const link = container.querySelector('a[aria-label]')
    expect(link).not.toBeNull()
    expect(link!.getAttribute('aria-label')).toMatch(/GARAN.*GÜÇLÜ AL.*87/)
  })
})
