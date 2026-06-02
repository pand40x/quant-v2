import { useQuery } from '@tanstack/react-query'

import { fetchAlgorithms } from '@/lib/api'

export function useAlgorithms() {
  return useQuery({
    queryKey: ['algorithms'],
    queryFn: fetchAlgorithms,
    staleTime: Infinity,
  })
}
