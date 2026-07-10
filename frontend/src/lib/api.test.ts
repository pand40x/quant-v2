import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  fetchBacktestBenchmarkSet,
  fetchMarketPulseSnapshot,
  fetchMonthlyStrategy,
  fetchPicks,
  fetchScanner,
  fetchStockHistory,
} from './api'

describe('fetchMarketPulseSnapshot', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        date: '2026-07-10',
        count: 261,
        label_distribution: { STRONG_BUY: 12, BUY: 34, HOLD: 80, AVOID: 135 },
      }),
    } as Response))
  })

  afterEach(() => { vi.unstubAllGlobals() })

  it('maps scanner distribution to the compact top-bar snapshot', async () => {
    const snapshot = await fetchMarketPulseSnapshot()

    expect(fetch).toHaveBeenCalledWith(expect.stringContaining('/api/scanner'))
    expect(snapshot).toEqual({
      date: '2026-07-10',
      n_total: 261,
      n_strong_buy: 12,
      n_buy: 34,
      n_hold: 80,
      n_avoid: 135,
    })
  })
})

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

describe('fetchMonthlyStrategy', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        strategy_id: 'momentum_breakout',
        month: '2026-06',
        opening_trading_date: '2026-06-01',
        snapshot_date: '2026-06-01',
        latest_signal_date: '2026-06-05',
        opening_snapshot_available: true,
        regime: 'BULL',
        top_n: 12,
        sector_cap: 2,
        weighting: 'equal',
        stop_loss_pct: 0.1,
        rebalance_time: '10:30',
        execution_rule: 'Ayın ilk işlem günü al.',
        risk_rule: 'Stop.',
        cash_rule: 'Nakit.',
        picks: [{
          rank: 1,
          symbol: 'ASELS',
          combined_score: 70,
          label: 'BUY',
          last_price: 100,
          stop_loss: null,
          take_profit: null,
          sector: 'Savunma',
          regime: 'BULL',
          target_weight: 0.083333,
          entry_price: 100,
          stop_price: 90,
        }],
        current_picks: [],
        drift: {
          overlap_count: 1,
          changed_count: 0,
          removed_from_latest: [],
          added_in_latest: [],
          is_latest_same_snapshot: true,
        },
        warnings: [],
        evidence: {
          baseline_final_equity_x: 7,
          baseline_cagr: 0.9,
          baseline_max_drawdown: -0.2,
          stop_cash_final_equity_x: 6,
          stop_cash_cagr: 0.8,
          stop_cash_max_drawdown: -0.1,
          note: 'test',
        },
        operations: {
          checklist: [{ id: 'opening_snapshot', title: 'Snapshot', status: 'done', detail: 'tamam' }],
          stop_monitor: { breached_count: 0, near_count: 0, watch_count: 0, rows: [] },
          liquidity: { reference_capital: 1000000, high_risk_count: 0, rows: [] },
          macro_risk: { level: 'normal', score: 10, auto_trade: false, recommended_action: 'İzle.', indicators: [] },
          monthly_journal: { month: '2026-06', status: 'open', note: 'Açık ay.' },
        },
      }),
    } as Response))
  })

  afterEach(() => { vi.unstubAllGlobals() })

  it('keeps monthly operations payload for the strategy cockpit', async () => {
    const data = await fetchMonthlyStrategy('2026-06')

    expect(fetch).toHaveBeenCalledWith(expect.stringContaining('/api/strategy/monthly?month=2026-06'), { cache: 'no-store' })
    expect(data.operations?.checklist[0].status).toBe('done')
    expect(data.operations?.macro_risk.auto_trade).toBe(false)
  })
})

describe('fetchBacktestBenchmarkSet', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        strategy_id: 'momentum_breakout',
        start: '2023-06-01',
        end: '2026-06-01',
        years: 3,
        periods: 36,
        items: [
          {
            id: 'strategy',
            label: 'Aylık strateji',
            kind: 'strategy',
            actual_data: true,
            metrics: {
              cagr: 1.0,
              total_return: 7.0,
              sharpe: 2.1,
              max_drawdown: -0.18,
              win_rate: 0.72,
              vol_annual: 0.38,
              final_equity: 8.0,
            },
            comparison: {
              beat_months: null,
              beat_rate: null,
              excess_total_return: null,
              excess_cagr: null,
            },
            monthly_returns: [0.05],
            note_tr: 'test',
          },
        ],
        monthly: [{ date: '2023-06-01', strategy: 0.05, bist100_price: 0.02 }],
        notes: ['BIST100 tek karar kriteri değil.'],
      }),
    } as Response))
  })

  afterEach(() => { vi.unstubAllGlobals() })

  it('fetches the multi-anchor benchmark set without caching', async () => {
    const data = await fetchBacktestBenchmarkSet()

    expect(fetch).toHaveBeenCalledWith(expect.stringContaining('/api/backtest/benchmark-set'), { cache: 'no-store' })
    expect(data.items[0].id).toBe('strategy')
    expect(data.notes[0]).toContain('BIST100')
  })
})
