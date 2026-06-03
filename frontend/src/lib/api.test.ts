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

  it('maps v2 neutral health labels to caution with all component scores', async () => {
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        date: '2026-05-15',
        picks: [{
          symbol: 'GARAN',
          combined_score: 55,
          label: 'BUY',
          last_price: 100,
          stop_loss: null,
          take_profit: null,
          sector: 'Banka',
          regime: 'BULL',
          health: {
            score: 52,
            label: 'neutral',
            components: {
              rel_strength_60d: 44,
              momentum_20d: 61,
              trend_quality: 58,
              drawdown_resilience: 49,
              volume_ratio: 72,
              low_volatility: 37,
            },
          },
        }],
      }),
    } as Response)

    const data = await fetchPicks(10)

    expect(data.picks[0].health?.label).toBe('caution')
    expect(data.picks[0].health?.components.trend_quality).toBe(58)
    expect(data.picks[0].health?.components.low_volatility).toBe(37)
  })

  it('maps health scores into four UI bands', async () => {
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        date: '2026-05-15',
        picks: [
          { symbol: 'A', combined_score: 80, label: 'BUY', last_price: 1, stop_loss: null, take_profit: null, sector: null, regime: 'BULL', health: { score: 80, label: 'green', components: {} } },
          { symbol: 'B', combined_score: 70, label: 'BUY', last_price: 1, stop_loss: null, take_profit: null, sector: null, regime: 'BULL', health: { score: 70, label: 'green', components: {} } },
          { symbol: 'C', combined_score: 50, label: 'BUY', last_price: 1, stop_loss: null, take_profit: null, sector: null, regime: 'BULL', health: { score: 50, label: 'neutral', components: {} } },
          { symbol: 'D', combined_score: 34, label: 'BUY', last_price: 1, stop_loss: null, take_profit: null, sector: null, regime: 'BULL', health: { score: 34, label: 'red', components: {} } },
        ],
      }),
    } as Response)

    const data = await fetchPicks(10)

    expect(data.picks.map((p) => p.health?.label)).toEqual([
      'strong',
      'healthy',
      'caution',
      'deteriorating',
    ])
  })

  it('preserves company_name from the backend for ticker tooltips', async () => {
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        date: '2026-05-15',
        picks: [{
          symbol: 'GARAN',
          company_name: 'Türkiye Garanti Bankası A.Ş.',
          combined_score: 55,
          label: 'BUY',
          last_price: 100,
          stop_loss: null,
          take_profit: null,
          sector: 'Banka',
          regime: 'BULL',
        }],
      }),
    } as Response)

    const data = await fetchPicks(10)

    expect(data.picks[0].company_name).toBe('Türkiye Garanti Bankası A.Ş.')
  })

  it('normalizes canonical v2 score ids into legacy UI aliases', async () => {
    vi.mocked(fetch).mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        date: '2026-05-15',
        picks: [{
          symbol: 'RYGYO',
          combined_score: 72,
          label: 'STRONG_BUY',
          last_price: 100,
          stop_loss: null,
          take_profit: null,
          sector: 'GYO',
          regime: 'BULL',
          scores: {
            momentum_12_1: 93.85,
            momentum_acceleration: 86.15,
            mean_reversion_rsi: 33.06,
            piotroski_fscore: 62,
            analyst_consensus: 55,
            bank_quality: 48,
          },
        }],
      }),
    } as Response)

    const data = await fetchPicks(10)
    const scores = data.picks[0].scores

    expect(scores.momentum_12_1).toBe(93.85)
    expect(scores.momentum).toBe(93.85)
    expect(scores.momentum_acceleration).toBe(86.15)
    expect(scores.mom_acc).toBe(86.15)
    expect(scores.mean_reversion_rsi).toBe(33.06)
    expect(scores.mean_rev).toBe(33.06)
    expect(scores.fscore).toBe(62)
    expect(scores.analyst).toBe(55)
    expect(scores.bank_fscore).toBe(48)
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
