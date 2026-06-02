import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ReactElement } from 'react'

import HealthPill from '../HealthPill'

function wrap(ui: ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>)
}

describe('HealthPill', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          status: 'ok',
          db_ping_ms: 4.2,
          last_ingest_ts: '2026-05-11T17:45:00Z',
          stale: false,
        }),
      } as Response)
    )
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('renders green pill when health ok', async () => {
    wrap(<HealthPill />)
    await waitFor(() => {
      expect(screen.getByText(/status: ok/i)).toBeInTheDocument()
    })
    expect(screen.getByText(/4\.2/)).toBeInTheDocument()
  })

  it('renders error pill on fetch fail', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('network')))
    wrap(<HealthPill />)
    await waitFor(() => {
      expect(screen.getByText(/unreachable/i)).toBeInTheDocument()
    })
  })
})
