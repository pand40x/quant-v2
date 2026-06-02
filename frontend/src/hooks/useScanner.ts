import { useQuery } from '@tanstack/react-query'

import { DEFAULT_STRATEGY_ID, fetchScanner } from '@/lib/api'
import type { Label, ScannerResponse, SignalRow, StrategyId } from '@/lib/api'

export function useScanner(opts: {
  minScore?: number
  label?: Label
  limit?: number
  watchlistOnly?: boolean
  strategyId?: StrategyId
} = {}) {
  return useQuery({
    queryKey: ['scanner', opts],
    queryFn: () => fetchScanner(opts),
  })
}

/**
 * Shared query for the full, unfiltered scanner snapshot. Both the stock
 * detail page (`useStockSignal`) and any place that wants to filter the
 * snapshot client-side use this, so we hit the API once per session and
 * navigation between dashboard pre-fetch and stock-detail reads from the
 * same cache entry.
 *
 * `limit: 500` covers the current ~320-symbol universe with headroom.
 * `strategyId` defaults to production; the home toggle passes the alt id
 * which produces a distinct cache entry (different query key).
 */
export function useAllSignals<T = ScannerResponse>(opts?: {
  select?: (data: ScannerResponse) => T
  enabled?: boolean
  strategyId?: StrategyId
}) {
  const strategyId = opts?.strategyId ?? DEFAULT_STRATEGY_ID
  const queryOpts = { limit: 500, strategyId } as const
  return useQuery<ScannerResponse, Error, T>({
    queryKey: ['scanner', queryOpts],
    queryFn: () => fetchScanner(queryOpts),
    select: opts?.select,
    enabled: opts?.enabled,
    // Scanner data refreshes once per day after the 19:30 compute job.
    // 5 min staleTime is more than enough to deduplicate intra-session
    // navigations between dashboard and stock detail.
    staleTime: 5 * 60 * 1000,
    // Auto-refresh every 15 minutes — surfaces out-of-band manual
    // compute-signals triggers + powers the page "son güncelleme"
    // indicators. Suppressed in background tabs to save quota.
    refetchInterval: 15 * 60 * 1000,
    refetchIntervalInBackground: false,
  })
}

export type { SignalRow }
