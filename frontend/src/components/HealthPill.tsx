import { useQuery } from '@tanstack/react-query'

import { fetchHealth } from '@/lib/api'

export default function HealthPill() {
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ['health'],
    queryFn: fetchHealth,
    refetchInterval: 60_000,
  })

  if (isLoading) {
    return <span className="font-mono text-xs text-muted-foreground">health: checking…</span>
  }
  if (isError || !data) {
    return (
      <span className="rounded bg-neg/15 px-2 py-0.5 font-mono text-xs text-neg-soft">
        ● API unreachable: {error instanceof Error ? error.message : 'unknown'}
      </span>
    )
  }
  return (
    <span className="font-mono text-xs">
      <span className="rounded bg-pos/15 px-2 py-0.5 text-pos">● status: {data.status}</span>
      <span className="ml-2 tabular-nums text-muted-foreground">db_ping_ms: {data.db_ping_ms.toFixed(2)}</span>
    </span>
  )
}
