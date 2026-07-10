import type { LiveQuote, MonthlyStrategyPick } from './api'

/** Synthetic quote map for HISTORICAL period views: each pick priced at its
 * planned t+1 rebalance-exit close. Overlaying today's live quotes on a basket that closed
 * months ago produced absurd rows (RALYH Şubat-25: entry 77.57, live 213.40,
 * "+%175"); a past basket must be audited at its own execution-period exit. */
export function buildMonthEndQuotes(picks: MonthlyStrategyPick[]): Record<string, LiveQuote> {
  const out: Record<string, LiveQuote> = {}
  for (const pick of picks) {
    const price = pick.period_exit_price ?? pick.month_end_price
    if (typeof price === 'number' && Number.isFinite(price) && price > 0) {
      out[pick.symbol] = { price, previous_close: null, change_pct: null, source: 'dönem-çıkışı', ts: null }
    }
  }
  return out
}

export interface LiveBasketPositionStat {
  symbol: string
  hasLiveQuote: boolean
  quoteSource: string | null
  entryPrice: number | null
  currentPrice: number | null
  targetTl: number
  lots: number
  entryCostTl: number
  marketValueTl: number
  pnlTl: number
  pnlPct: number | null
  dailyPnlTl: number | null
  dailyPct: number | null
  stopDistancePct: number | null
  /** Sold at the stop per the monthly rule — value frozen at the stop
   * price, sits as cash for the rest of the month. */
  stoppedOut: boolean
  stopExitDate: string | null
}

export interface LiveBasketStats {
  positions: LiveBasketPositionStat[]
  liveQuoteCount: number
  fallbackCount: number
  coveragePct: number
  entryCostTl: number
  marketValueTl: number
  cashTl: number
  stoppedCount: number
  /** Proceeds of stop-sold positions (frozen at actual breaching closes). */
  stoppedCashTl: number
  pnlTl: number
  pnlPct: number | null
  dailyPnlTl: number
  dailyPctOnEntryCost: number | null
  winners: number
  losers: number
  flat: number
  best: LiveBasketPositionStat | null
  worst: LiveBasketPositionStat | null
  nearestStop: LiveBasketPositionStat | null
  latestQuoteTs: string | null
  sourceCounts: Record<string, number>
}

function finiteNumber(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

function round(value: number | null, digits = 4): number | null {
  if (value === null || !Number.isFinite(value)) return null
  const factor = 10 ** digits
  return Math.round(value * factor) / factor
}

function liveQuoteFor(symbol: string, quotes: Record<string, LiveQuote>): LiveQuote | null {
  const quote = quotes[symbol]
  return quote && finiteNumber(quote.price) !== null ? quote : null
}

function dailyPnl(lots: number, currentPrice: number | null, quote: LiveQuote | null): number | null {
  if (!quote || lots <= 0 || currentPrice === null) return null
  const previous = finiteNumber(quote.previous_close)
  if (previous !== null && previous > 0) return lots * (currentPrice - previous)
  const change = finiteNumber(quote.change_pct)
  if (change === null || change <= -1) return null
  const inferredPrevious = currentPrice / (1 + change)
  return lots * (currentPrice - inferredPrevious)
}

export function buildLiveBasketStats(
  picks: MonthlyStrategyPick[],
  quotes: Record<string, LiveQuote>,
  capital: number,
): LiveBasketStats {
  const sourceCounts: Record<string, number> = {}
  let latestQuoteTs: string | null = null

  const positions = picks.map((pick): LiveBasketPositionStat => {
    const quote = liveQuoteFor(pick.symbol, quotes)
    const hasLiveQuote = quote !== null
    const entryPrice = finiteNumber(pick.entry_price) ?? finiteNumber(pick.last_price)
    const stopPrice = finiteNumber(pick.stop_price)
    const stopExitPrice = finiteNumber(pick.stop_exit_price)
    const stoppedOut = pick.stopped_out === true && (stopExitPrice !== null || stopPrice !== null)
    // A stop-sold position is CASH at the actual breaching close for the rest
    // of the month — its value must not ride the live quote back up (or down).
    // Without a live quote the honest value is UNKNOWN: totals carry the
    // position at cost (neutral) and the row shows "veri yok" instead of a
    // fake P&L off the weeks-old opening-snapshot close.
    const currentPrice = stoppedOut ? (stopExitPrice ?? stopPrice) : quote?.price ?? null
    const targetTl = capital * (finiteNumber(pick.target_weight) ?? (picks.length ? 1 / picks.length : 0))
    const lots = entryPrice && entryPrice > 0 ? Math.floor(targetTl / entryPrice) : 0
    const entryCostTl = lots * (entryPrice ?? 0)
    const marketValueTl = lots * (currentPrice ?? entryPrice ?? 0)
    const pnlTl = marketValueTl - entryCostTl
    const pnlPct = currentPrice !== null && entryCostTl > 0 ? pnlTl / entryCostTl : null
    const dayPnl = stoppedOut ? null : dailyPnl(lots, currentPrice, quote)
    const stopDistancePct = !stoppedOut && currentPrice && stopPrice && stopPrice > 0
      ? currentPrice / stopPrice - 1
      : null

    if (!stoppedOut && quote?.source) sourceCounts[quote.source] = (sourceCounts[quote.source] ?? 0) + 1
    if (quote?.ts && (!latestQuoteTs || quote.ts > latestQuoteTs)) latestQuoteTs = quote.ts

    return {
      symbol: pick.symbol,
      hasLiveQuote,
      quoteSource: quote?.source ?? null,
      entryPrice: round(entryPrice, 2),
      currentPrice: round(currentPrice, 2),
      targetTl: round(targetTl, 2) ?? 0,
      lots,
      entryCostTl: round(entryCostTl, 2) ?? 0,
      marketValueTl: round(marketValueTl, 2) ?? 0,
      pnlTl: round(pnlTl, 2) ?? 0,
      pnlPct: round(pnlPct),
      dailyPnlTl: round(dayPnl, 2),
      dailyPct: stoppedOut ? null : round(finiteNumber(quote?.change_pct)),
      stopDistancePct: round(stopDistancePct),
      stoppedOut,
      stopExitDate: pick.stop_exit_date ?? null,
    }
  })

  const active = positions.filter((position) => !position.stoppedOut)
  const stopped = positions.filter((position) => position.stoppedOut)
  const liveQuoteCount = active.filter((position) => position.hasLiveQuote).length
  const entryCostTl = positions.reduce((sum, position) => sum + position.entryCostTl, 0)
  const marketValueTl = positions.reduce((sum, position) => sum + position.marketValueTl, 0)
  const stoppedCashTl = stopped.reduce((sum, position) => sum + position.marketValueTl, 0)
  const pnlTl = marketValueTl - entryCostTl
  const dailyPnlTl = positions.reduce((sum, position) => sum + (position.dailyPnlTl ?? 0), 0)
  const withPnl = positions.filter((position) => position.pnlPct !== null)
  const withStop = positions.filter((position) => position.stopDistancePct !== null)

  return {
    positions,
    liveQuoteCount,
    fallbackCount: active.length - liveQuoteCount,
    coveragePct: round(active.length ? liveQuoteCount / active.length : 0) ?? 0,
    entryCostTl: round(entryCostTl, 2) ?? 0,
    marketValueTl: round(marketValueTl, 2) ?? 0,
    cashTl: round(Math.max(0, capital - entryCostTl), 2) ?? 0,
    stoppedCount: stopped.length,
    stoppedCashTl: round(stoppedCashTl, 2) ?? 0,
    pnlTl: round(pnlTl, 2) ?? 0,
    pnlPct: entryCostTl > 0 ? round(pnlTl / entryCostTl) : null,
    dailyPnlTl: round(dailyPnlTl, 2) ?? 0,
    dailyPctOnEntryCost: entryCostTl > 0 ? round(dailyPnlTl / entryCostTl) : null,
    winners: withPnl.filter((position) => (position.pnlPct ?? 0) > 0).length,
    losers: withPnl.filter((position) => (position.pnlPct ?? 0) < 0).length,
    flat: withPnl.filter((position) => position.pnlPct === 0).length,
    best: withPnl.reduce<LiveBasketPositionStat | null>(
      (best, position) => (!best || (position.pnlPct ?? -Infinity) > (best.pnlPct ?? -Infinity) ? position : best),
      null,
    ),
    worst: withPnl.reduce<LiveBasketPositionStat | null>(
      (worst, position) => (!worst || (position.pnlPct ?? Infinity) < (worst.pnlPct ?? Infinity) ? position : worst),
      null,
    ),
    nearestStop: withStop.reduce<LiveBasketPositionStat | null>(
      (nearest, position) => (
        !nearest || (position.stopDistancePct ?? Infinity) < (nearest.stopDistancePct ?? Infinity) ? position : nearest
      ),
      null,
    ),
    latestQuoteTs,
    sourceCounts,
  }
}
