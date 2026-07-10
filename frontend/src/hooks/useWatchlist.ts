import { useMutation, useQuery } from '@tanstack/react-query'

// quant-v2 has no portfolio/watchlist backend. These are no-network stubs so
// the scanner's watchlist star/filter degrade gracefully (always empty, no
// failed /api/portfolio requests). Re-point at a real endpoint if/when added.
const EMPTY = { name: 'default', symbols: [] as string[], updated_at: '' }

export function useWatchlist() {
  return useQuery({
    queryKey: ['portfolio', 'watchlist'],
    queryFn: async () => EMPTY,
    staleTime: Infinity,
  })
}

export function useAddToWatchlist() {
  return useMutation({
    mutationFn: async (symbol: string) => {
      void symbol
      return EMPTY
    },
  })
}

export function useRemoveFromWatchlist() {
  return useMutation({
    mutationFn: async (symbol: string) => {
      void symbol
      return EMPTY
    },
  })
}
