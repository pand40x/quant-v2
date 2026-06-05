import type { LiveQuote, MonthlyStrategyPick } from './api'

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
}

export interface LiveBasketStats {
  positions: LiveBasketPositionStat[]
  liveQuoteCount: number
  fallbackCount: number
  coveragePct: number
  entryCostTl: number
  marketValueTl: number
  cashTl: number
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
    const currentPrice = quote?.price ?? finiteNumber(pick.last_price) ?? entryPrice
    const targetTl = capital * (finiteNumber(pick.target_weight) ?? (picks.length ? 1 / picks.length : 0))
    const lots = entryPrice && entryPrice > 0 ? Math.floor(targetTl / entryPrice) : 0
    const entryCostTl = lots * (entryPrice ?? 0)
    const marketValueTl = lots * (currentPrice ?? 0)
    const pnlTl = marketValueTl - entryCostTl
    const pnlPct = entryCostTl > 0 ? pnlTl / entryCostTl : null
    const dayPnl = dailyPnl(lots, currentPrice, quote)
    const stopPrice = finiteNumber(pick.stop_price)
    const stopDistancePct = currentPrice && stopPrice && stopPrice > 0 ? currentPrice / stopPrice - 1 : null

    if (quote?.source) sourceCounts[quote.source] = (sourceCounts[quote.source] ?? 0) + 1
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
      dailyPct: round(finiteNumber(quote?.change_pct)),
      stopDistancePct: round(stopDistancePct),
    }
  })

  const liveQuoteCount = positions.filter((position) => position.hasLiveQuote).length
  const entryCostTl = positions.reduce((sum, position) => sum + position.entryCostTl, 0)
  const marketValueTl = positions.reduce((sum, position) => sum + position.marketValueTl, 0)
  const pnlTl = marketValueTl - entryCostTl
  const dailyPnlTl = positions.reduce((sum, position) => sum + (position.dailyPnlTl ?? 0), 0)
  const withPnl = positions.filter((position) => position.pnlPct !== null)
  const withStop = positions.filter((position) => position.stopDistancePct !== null)

  return {
    positions,
    liveQuoteCount,
    fallbackCount: positions.length - liveQuoteCount,
    coveragePct: round(positions.length ? liveQuoteCount / positions.length : 0) ?? 0,
    entryCostTl: round(entryCostTl, 2) ?? 0,
    marketValueTl: round(marketValueTl, 2) ?? 0,
    cashTl: round(Math.max(0, capital - entryCostTl), 2) ?? 0,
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
