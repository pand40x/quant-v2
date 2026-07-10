import { describe, expect, it } from 'vitest'

import { buildLiveBasketStats, buildMonthEndQuotes } from './monthly-strategy-stats'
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
    // BBB has no live quote → its value is UNKNOWN: carried at cost in the
    // totals, P&L null on the row (no fake loss off the stale snapshot).
    expect(stats.marketValueTl).toBe(10_500)
    expect(stats.pnlTl).toBe(500)
    expect(stats.pnlPct).toBe(0.05)
    expect(stats.dailyPnlTl).toBe(500)
    expect(stats.dailyPctOnEntryCost).toBe(0.05)
    expect(stats.winners).toBe(1)
    expect(stats.losers).toBe(0)
    const bbb = stats.positions.find((position) => position.symbol === 'BBB')
    expect(bbb?.currentPrice).toBeNull()
    expect(bbb?.pnlPct).toBeNull()
    expect(bbb?.stopDistancePct).toBeNull()
    expect(stats.best?.symbol).toBe('AAA')
    expect(stats.worst?.symbol).toBe('AAA')
    expect(stats.nearestStop?.symbol).toBe('AAA')
    expect(stats.latestQuoteTs).toBe('2026-06-05T10:35:00Z')
  })
})

describe('buildLiveBasketStats — stop-cash model', () => {
  it('freezes a stopped-out position at its breaching close instead of riding the live quote', () => {
    const picks: MonthlyStrategyPick[] = [
      {
        ...pickBase,
        rank: 1,
        symbol: 'STOPPED',
        last_price: 100,
        target_weight: 1,
        entry_price: 100,
        stop_price: 90,
        stopped_out: true,
        stop_exit_date: '2026-06-10',
        stop_exit_price: 88,
      },
    ]
    // The stock recovered to 105 — but the rule sold at the 88 close; P/L must stay -12%.
    const quotes: Record<string, LiveQuote> = {
      STOPPED: { price: 105, previous_close: 100, change_pct: 0.05, source: 'intraday', ts: null },
    }

    const stats = buildLiveBasketStats(picks, quotes, 10_000)
    const position = stats.positions[0]

    expect(position.stoppedOut).toBe(true)
    expect(position.currentPrice).toBe(88)
    expect(position.pnlPct).toBe(-0.12)
    expect(position.dailyPnlTl).toBeNull()
    expect(position.stopDistancePct).toBeNull()
    expect(stats.stoppedCount).toBe(1)
    expect(stats.stoppedCashTl).toBe(8_800) // 100 lot × 88 TL, cash
    expect(stats.pnlTl).toBe(-1_200)
    expect(stats.nearestStop).toBeNull()
    // Coverage counts only ACTIVE positions; a frozen cash slot needs no quote.
    expect(stats.fallbackCount).toBe(0)
  })
})

describe('buildMonthEndQuotes', () => {
  it('prices historical baskets at planned period exits, skipping missing ones', () => {
    const picks = [
      { ...pickBase, rank: 1, symbol: 'AAA', last_price: 100, target_weight: 0.5, entry_price: 100, stop_price: 90, period_exit_price: 111 },
      { ...pickBase, rank: 2, symbol: 'BBB', last_price: 95, target_weight: 0.5, entry_price: 100, stop_price: 90, period_exit_price: null },
    ] as MonthlyStrategyPick[]

    const quotes = buildMonthEndQuotes(picks)

    expect(quotes.AAA).toEqual({ price: 111, previous_close: null, change_pct: null, source: 'dönem-çıkışı', ts: null })
    expect(quotes.BBB).toBeUndefined()
  })
})
