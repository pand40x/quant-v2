import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { fetchPicks, fetchScanner, fetchStockHistory, fetchStrategyCatalog } from './api'

describe('fetchPicks', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        date: '2026-05-15',
        picks: [],
        primary_picks: [],
        supplemental_picks: [],
        summary: {
          primary_count: 0,
          supplemental_count: 0,
          sector_count: 0,
          sector_distribution: {},
        },
      }),
    } as Response))
  })

  afterEach(() => { vi.unstubAllGlobals() })

  it('calls /api/picks with limit query', async () => {
    const data = await fetchPicks(10)
    expect(fetch).toHaveBeenCalledWith(expect.stringContaining('/api/picks?limit=10'))
    expect(fetch).toHaveBeenCalledWith(expect.stringContaining('include_supplemental=true'))
    expect(data.picks).toEqual([])
  })
})

describe('fetchScanner', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ date: '2026-05-11', rows: [] }),
    } as Response))
  })

  afterEach(() => { vi.unstubAllGlobals() })

  it('passes min_score and label as query params', async () => {
    await fetchScanner({ minScore: 60, label: 'STRONG_BUY' })
    expect(fetch).toHaveBeenCalledWith(expect.stringContaining('min_score=60'))
    expect(fetch).toHaveBeenCalledWith(expect.stringContaining('label=STRONG_BUY'))
  })

  it('omits undefined filters', async () => {
    await fetchScanner({})
    const url = (fetch as ReturnType<typeof vi.fn>).mock.calls[0][0] as string
    expect(url).not.toContain('label=')
  })
})

describe('fetchStockHistory', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ symbol: 'GARAN', bars: [] }),
    } as Response))
  })

  afterEach(() => { vi.unstubAllGlobals() })

  it('calls /api/stocks/SYMBOL/history with days param', async () => {
    await fetchStockHistory('GARAN', 90)
    expect(fetch).toHaveBeenCalledWith(expect.stringContaining('/api/stocks/GARAN/history?days=90'))
  })
})

describe('fetchStrategyCatalog', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ strategies: [] }),
    } as Response))
  })

  afterEach(() => { vi.unstubAllGlobals() })

  it('fetches strategy catalog from backend', async () => {
    await fetchStrategyCatalog()
    expect(fetch).toHaveBeenCalledWith(expect.stringContaining('/api/strategies/catalog'))
  })
})
