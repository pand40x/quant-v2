import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { addWatchlistSymbol, fetchWatchlist, removeWatchlistSymbol } from '@/lib/api'

const KEY = ['portfolio', 'watchlist'] as const

export function useWatchlist() {
  return useQuery({
    queryKey: KEY,
    queryFn: fetchWatchlist,
    staleTime: 30_000,
    // Cross-device watchlist edits + 15-min portfolio refresh cycle.
    refetchInterval: 15 * 60 * 1000,
    refetchIntervalInBackground: false,
  })
}

export function useAddToWatchlist() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (symbol: string) => addWatchlistSymbol(symbol),
    onSuccess: (data) => {
      qc.setQueryData(KEY, data)
      qc.invalidateQueries({ queryKey: ['scanner'] })
    },
  })
}

export function useRemoveFromWatchlist() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (symbol: string) => removeWatchlistSymbol(symbol),
    onSuccess: (data) => {
      qc.setQueryData(KEY, data)
      qc.invalidateQueries({ queryKey: ['scanner'] })
    },
  })
}
