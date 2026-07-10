import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ReactElement } from 'react'

vi.mock('@tanstack/react-router', () => ({
  Link: ({ children, ...props }: any) => {
    const { activeProps: _activeProps, params: _params, ...rest } = props
    return <a {...rest}>{children}</a>
  },
}))

import ScannerTable from '../ScannerTable'

function wrap(ui: ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>)
}

const sample = {
  date: '2026-05-11',
  signals: [
    { symbol: 'GARAN', combined_score: 87, label: 'STRONG_BUY', last_price: 124.30, stop_loss: 116.80, scores: { momentum: 92 }, features: { mom_12_1: 0.25, rsi: 58 }, veto_reasons: [], regime: 'BULL',
      sector: 'Banka', return_1d: 0.024, return_5d: 0.082, return_1m: 0.146 },
    { symbol: 'ASELS', combined_score: 81, label: 'STRONG_BUY', last_price: 64.85, stop_loss: 60.10, scores: { momentum: 85 }, features: { rsi: 62 }, veto_reasons: [], regime: 'BULL',
      sector: 'Savunma', return_1d: 0.011, return_5d: 0.054, return_1m: 0.098 },
    { symbol: 'EREGL', combined_score: 73, label: 'BUY', last_price: 45.12, stop_loss: 41.90, scores: { momentum: 75 }, features: { rsi: 54 }, veto_reasons: [], regime: 'BULL',
      sector: 'Metal', return_1d: -0.008, return_5d: 0.031, return_1m: 0.072 },
    { symbol: 'SISE', combined_score: 31, label: 'AVOID', last_price: 56.20, stop_loss: null, scores: { momentum: 28 }, features: { rsi: 38 }, veto_reasons: [], regime: 'BULL',
      sector: 'Cam', return_1d: -0.015, return_5d: -0.042, return_1m: -0.063 },
  ],
}

describe('ScannerTable', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true, json: async () => sample,
    } as Response))
  })

  afterEach(() => { vi.unstubAllGlobals() })

  it('renders all rows', async () => {
    wrap(<ScannerTable />)
    await waitFor(() => {
      expect(screen.getByText('GARAN')).toBeInTheDocument()
      expect(screen.getByText('SISE')).toBeInTheDocument()
    })
  })

  it('default-sorts by combined_score desc (GARAN first)', async () => {
    wrap(<ScannerTable />)
    await waitFor(() => {
      const rows = screen.getAllByRole('row')
      expect(rows[1]).toHaveTextContent('GARAN')
    })
  })

  it('renders sector column', async () => {
    wrap(<ScannerTable />)
    await waitFor(() => {
      expect(screen.getByText('Banka')).toBeInTheDocument()
    })
  })

  it('toggles aria-sort on header click between ascending and descending', async () => {
    wrap(<ScannerTable />)
    // Wait for data to load
    await waitFor(() => {
      expect(screen.getByText('GARAN')).toBeInTheDocument()
    })

    // The "Sembol" header is sortable; start state is unsorted ('none') for it.
    const symbolHeader = screen.getByText('Sembol').closest('th')!
    expect(symbolHeader).toHaveAttribute('aria-sort', 'none')

    // First click → ascending
    fireEvent.click(symbolHeader)
    await waitFor(() => {
      expect(symbolHeader).toHaveAttribute('aria-sort', 'ascending')
    })

    // Second click → descending
    fireEvent.click(symbolHeader)
    await waitFor(() => {
      expect(symbolHeader).toHaveAttribute('aria-sort', 'descending')
    })
  })

  it('default-sorted "Skor" header reports aria-sort=descending', async () => {
    wrap(<ScannerTable />)
    await waitFor(() => {
      expect(screen.getByText('GARAN')).toBeInTheDocument()
    })
    const scoreHeader = screen.getByText('Skor').closest('th')!
    expect(scoreHeader).toHaveAttribute('aria-sort', 'descending')
  })
})
