import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ReactNode } from 'react'

import { useAllSignals } from '@/hooks/useScanner'
import { useStockSignal } from '@/hooks/useStockDetail'

const sample = {
  date: '2026-05-16',
  signals: [
    {
      symbol: 'GARAN',
      combined_score: 87,
      label: 'STRONG_BUY',
      last_price: 124.3,
      stop_loss: 116.8,
      take_profit: null,
      exit_reason: null,
      scores: { momentum: 92 },
      features: {},
      veto_reasons: [],
      regime: 'BULL',
      sector: 'Banka',
      return_1d: 0.024,
      return_5d: 0.082,
      return_1m: 0.146,
      suggested_position_pct: null,
    },
    {
      symbol: 'ASELS',
      combined_score: 81,
      label: 'STRONG_BUY',
      last_price: 64.85,
      stop_loss: 60.1,
      take_profit: null,
      exit_reason: null,
      scores: { momentum: 85 },
      features: {},
      veto_reasons: [],
      regime: 'BULL',
      sector: 'Savunma',
      return_1d: 0.011,
      return_5d: 0.054,
      return_1m: 0.098,
      suggested_position_pct: null,
    },
  ],
}

function makeWrapper(qc: QueryClient) {
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  )
}

describe('useStockSignal cache reuse (H19)', () => {
  let fetchMock: ReturnType<typeof vi.fn>

  beforeEach(() => {
    fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => sample,
    } as Response)
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('reuses the useAllSignals cache entry instead of issuing a second fetch', async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const wrapper = makeWrapper(qc)

    // Page 1: dashboard primes the cache.
    const { result: allSignals } = renderHook(() => useAllSignals(), { wrapper })
    await waitFor(() => expect(allSignals.current.data).toBeDefined())
    expect(fetchMock).toHaveBeenCalledTimes(1)

    // Page 2: stock-detail reads the same cache entry via select().
    const { result: signal } = renderHook(() => useStockSignal('GARAN'), {
      wrapper,
    })
    await waitFor(() => expect(signal.current.data).toBeDefined())

    expect(signal.current.data?.symbol).toBe('GARAN')
    // Critical assertion: no second network call.
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('returns undefined when the symbol is not in the snapshot', async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const wrapper = makeWrapper(qc)

    const { result } = renderHook(() => useStockSignal('NOPE'), { wrapper })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.data).toBeUndefined()
  })
})
