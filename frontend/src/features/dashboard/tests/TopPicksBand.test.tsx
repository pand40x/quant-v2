import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ReactElement } from 'react'

vi.mock('@tanstack/react-router', () => ({
  Link: ({ children, ...props }: any) => {
    const { activeProps: _activeProps, params: _params, ...rest } = props
    return <a {...rest}>{children}</a>
  },
}))

import TopPicksBand from '../TopPicksBand'

function wrap(ui: ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>)
}

const samplePicks = {
  date: '2026-05-15',
  picks: [
    { symbol: 'ENE1', combined_score: 95, label: 'STRONG_BUY', last_price: 124.30,
      stop_loss: null, scores: { momentum: 95 }, features: {}, veto_reasons: [], regime: 'BULL', sector: 'Enerji' },
    { symbol: 'ENE2', combined_score: 94, label: 'STRONG_BUY', last_price: 64.85,
      stop_loss: null, scores: { momentum: 94 }, features: {}, veto_reasons: [], regime: 'BULL', sector: 'Enerji' },
    { symbol: 'BANK1', combined_score: 90, label: 'BUY', last_price: 48.10,
      stop_loss: null, scores: { momentum: 90 }, features: {}, veto_reasons: [], regime: 'BULL', sector: 'Banka' },
  ],
  primary_picks: [
    { symbol: 'ENE1', combined_score: 95, label: 'STRONG_BUY', last_price: 124.30,
      stop_loss: null, scores: { momentum: 95 }, features: {}, veto_reasons: [], regime: 'BULL', sector: 'Enerji' },
    { symbol: 'ENE2', combined_score: 94, label: 'STRONG_BUY', last_price: 64.85,
      stop_loss: null, scores: { momentum: 94 }, features: {}, veto_reasons: [], regime: 'BULL', sector: 'Enerji' },
    { symbol: 'BANK1', combined_score: 90, label: 'BUY', last_price: 48.10,
      stop_loss: null, scores: { momentum: 90 }, features: {}, veto_reasons: [], regime: 'BULL', sector: 'Banka' },
  ],
  supplemental_picks: [
    { symbol: 'ENE3', combined_score: 92, label: 'BUY', last_price: 52.10,
      stop_loss: null, scores: { momentum: 92 }, features: {}, veto_reasons: [], regime: 'BULL', sector: 'Enerji' },
  ],
  summary: {
    primary_count: 3,
    supplemental_count: 1,
    sector_count: 2,
    sector_distribution: { Enerji: 3, Banka: 1 },
  },
}

describe('TopPicksBand', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true, json: async () => samplePicks,
    } as Response))
  })

  afterEach(() => { vi.unstubAllGlobals() })

  it('renders pick cards from API', async () => {
    wrap(<TopPicksBand />)
    await waitFor(() => {
      expect(screen.getByText('ENE1')).toBeInTheDocument()
      expect(screen.getByText('ENE2')).toBeInTheDocument()
      expect(screen.getByText('BANK1')).toBeInTheDocument()
    })
  })

  it('renders diversified primary summary and supplemental groups', async () => {
    wrap(<TopPicksBand />)
    await waitFor(() => {
      expect(screen.getByText(/Bugünün Öne Çıkan Adayları/i)).toBeInTheDocument()
      expect(screen.getByText(/3 ana aday · 2 sektör/i)).toBeInTheDocument()
      expect(screen.getByText(/Ek güçlü adaylar/i)).toBeInTheDocument()
      expect(screen.getByText(/Enerji \(1\)/i)).toBeInTheDocument()
      expect(screen.getByText('ENE3')).toBeInTheDocument()
    })
  })

  it('shows empty state when no picks', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true, json: async () => ({ date: null, picks: [] }),
    } as Response))
    wrap(<TopPicksBand />)
    await waitFor(() => {
      expect(screen.getByText(/Henüz aday yok/i)).toBeInTheDocument()
    })
  })

  it('falls back to legacy picks when richer fields are absent', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        date: '2026-05-15',
        picks: [
          { symbol: 'GARAN', combined_score: 87, label: 'STRONG_BUY', last_price: 124.30,
            stop_loss: null, scores: { momentum: 90 }, features: {}, veto_reasons: [], regime: 'BULL', sector: 'Banka' },
        ],
      }),
    } as Response))

    wrap(<TopPicksBand />)

    await waitFor(() => {
      expect(screen.getByText('GARAN')).toBeInTheDocument()
      expect(screen.getByText(/1 ana aday · 1 sektör/i)).toBeInTheDocument()
    })
  })
})
