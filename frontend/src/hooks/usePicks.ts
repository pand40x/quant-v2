import { useQuery } from '@tanstack/react-query'

import { DEFAULT_STRATEGY_ID, fetchPicks } from '@/lib/api'
import type { StrategyId } from '@/lib/api'

export function usePicks(limit = 10, strategyId: StrategyId = DEFAULT_STRATEGY_ID) {
  return useQuery({
    queryKey: ['picks', limit, strategyId],
    queryFn: () => fetchPicks(limit, strategyId),
  })
}
