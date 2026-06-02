import { useQuery } from '@tanstack/react-query'

import { fetchHealth } from '@/lib/api'
import { cn, formatAgeTr } from '@/lib/format'

/** Top-of-app banner showing "son hesaplama" (last compute) timestamp.
 *  Always visible when a compute timestamp exists; switches to warn style
 *  when /health flags the data as stale. Legacy parity — users always
 *  know when picks were last produced without having to dig into the
 *  monitor sidebar. */
export default function StaleBanner() {
  const { data } = useQuery({ queryKey: ['health'], queryFn: fetchHealth })

  if (!data || !data.last_compute_at) return null

  const age = formatAgeTr(data.last_compute_at)
  const computed = new Date(data.last_compute_at).toLocaleString('tr-TR')
  const stale = data.stale

  return (
    <div
      className={cn(
        'border-b px-6 py-1.5 font-mono text-[11px]',
        stale
          ? 'border-warn/40 bg-warn/10 text-warn'
          : 'border-border/30 bg-card/30 text-muted-foreground',
      )}
    >
      {stale ? '⚠ ' : '· '}
      Son hesaplama: <span className="text-foreground/85">{computed}</span>{' '}
      <span className="text-muted-foreground/70">({age} önce)</span>
      {stale && <span className="ml-2">— veri akışı durmuş olabilir</span>}
    </div>
  )
}
