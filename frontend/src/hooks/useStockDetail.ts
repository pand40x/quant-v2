import { useQuery } from '@tanstack/react-query'

import { fetchStockHistory } from '@/lib/api'
import { useAllSignals } from '@/hooks/useScanner'

export function useStockHistory(symbol: string, days = 180) {
  return useQuery({
    queryKey: ['stock-history', symbol, days],
    queryFn: () => fetchStockHistory(symbol, days),
    enabled: !!symbol,
  })
}

/**
 * Pull this symbol from the latest scanner snapshot. Reuses the shared
 * `useAllSignals` cache entry, so navigation from the dashboard to a
 * stock-detail page does not retrigger the 200-row scanner fetch.
 *
 * Returns `undefined` (not throws) when the symbol is absent from the
 * snapshot — callers should treat that as "no signal today" and render
 * an empty state.
 */
export function useStockSignal(symbol: string) {
  return useAllSignals({
    enabled: !!symbol,
    select: (resp) => resp.rows.find((r) => r.symbol === symbol),
  })
}
