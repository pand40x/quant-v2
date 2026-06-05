import { describe, expect, it } from 'vitest'

import { buildLiveBasketStats } from './monthly-strategy-stats'
import type { LiveQuote, MonthlyStrategyPick } from './api'

const pickBase = {
  company_name: null,
  combined_score: 70,
  label: 'BUY',
  stop_loss: null,
  take_profit: null,
  exit_reason: null,
  scores: {},
  features: {},
  veto_reasons: [],
  regime: 'BULL',
  sector: null,
  return_1d: null,
  return_5d: null,
  return_1m: null,
  suggested_position_pct: null,
} satisfies Omit<MonthlyStrategyPick, 'rank' | 'symbol' | 'last_price' | 'target_weight' | 'entry_price' | 'stop_price'>

describe('buildLiveBasketStats', () => {
  it('summarizes live quote coverage, lot-rounded PnL, daily impact and nearest stop', () => {
    const picks: MonthlyStrategyPick[] = [
      {
        ...pickBase,
        rank: 1,
        symbol: 'AAA',
        last_price: 100,
        target_weight: 0.5,
        entry_price: 100,
        stop_price: 90,
      },
      {
        ...pickBase,
        rank: 2,
        symbol: 'BBB',
        last_price: 95,
        target_weight: 0.5,
        entry_price: 100,
        stop_price: 90,
      },
    ]
    const quotes: Record<string, LiveQuote> = {
      AAA: {
        price: 110,
        previous_close: 100,
        change_pct: 0.1,
        source: 'intraday',
        ts: '2026-06-05T10:35:00Z',
      },
    }

    const stats = buildLiveBasketStats(picks, quotes, 10_000)

    expect(stats.liveQuoteCount).toBe(1)
    expect(stats.fallbackCount).toBe(1)
    expect(stats.coveragePct).toBe(0.5)
    expect(stats.entryCostTl).toBe(10_000)
    expect(stats.marketValueTl).toBe(10_250)
    expect(stats.pnlTl).toBe(250)
    expect(stats.pnlPct).toBe(0.025)
    expect(stats.dailyPnlTl).toBe(500)
    expect(stats.dailyPctOnEntryCost).toBe(0.05)
    expect(stats.winners).toBe(1)
    expect(stats.losers).toBe(1)
    expect(stats.best?.symbol).toBe('AAA')
    expect(stats.worst?.symbol).toBe('BBB')
    expect(stats.nearestStop?.symbol).toBe('BBB')
    expect(stats.latestQuoteTs).toBe('2026-06-05T10:35:00Z')
  })
})
