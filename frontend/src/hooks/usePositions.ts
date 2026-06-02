import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  closePosition,
  deletePosition,
  fetchPositions,
  openPosition,
} from '@/lib/api'
import type { ClosePositionInput, OpenPositionInput, PositionStatus } from '@/lib/api'

const KEY = (status: PositionStatus) => ['portfolio', 'positions', status] as const

/** 15-minute auto-refresh interval — aligned with the user's mental
 * model of the data cycle. Backend `current_price` actually comes from
 * the Price collection (daily close, refreshed by 19:30 cron), so most
 * 15-min ticks won't bring new numbers — but polling validates that the
 * API is up, captures out-of-band manual recomputes, and powers the
 * "son güncelleme: X ago" liveness indicator in the UI. */
const AUTO_REFRESH_MS = 15 * 60 * 1000

export function usePositions(status: PositionStatus = 'all') {
  return useQuery({
    queryKey: KEY(status),
    queryFn: () => fetchPositions(status),
    staleTime: 15_000,
    refetchInterval: AUTO_REFRESH_MS,
    refetchIntervalInBackground: false,
  })
}

function _invalidateAll(qc: ReturnType<typeof useQueryClient>) {
  qc.invalidateQueries({ queryKey: ['portfolio', 'positions'] })
}

export function useOpenPosition() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: OpenPositionInput) => openPosition(body),
    onSuccess: () => _invalidateAll(qc),
  })
}

export function useClosePosition() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: ClosePositionInput }) =>
      closePosition(id, body),
    onSuccess: () => _invalidateAll(qc),
  })
}

export function useDeletePosition() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => deletePosition(id),
    onSuccess: () => _invalidateAll(qc),
  })
}
