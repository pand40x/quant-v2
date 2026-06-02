import { Link } from '@tanstack/react-router'

import type { SignalRow } from '@/lib/api'
import { cn, scoreColor } from '@/lib/format'

const UNKNOWN_SECTOR = 'Bilinmiyor'

function normalizedSector(sector: string | null) {
  return sector?.trim() || UNKNOWN_SECTOR
}

function groupBySector(picks: SignalRow[]) {
  const groups = new Map<string, SignalRow[]>()
  for (const pick of picks) {
    const sector = normalizedSector(pick.sector)
    const rows = groups.get(sector) ?? []
    rows.push(pick)
    groups.set(sector, rows)
  }
  return Array.from(groups.entries())
}

export default function SupplementalPicksGroups({ picks }: { picks: SignalRow[] }) {
  const groups = groupBySector(picks)
  if (groups.length === 0) return null

  return (
    <div className="mt-4 rounded-lg border border-border/80 bg-muted/10 p-3">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h3 className="font-mono text-[11px] font-semibold uppercase tracking-[0.18em] text-muted-foreground">
          Ek güçlü adaylar
        </h3>
        <span className="font-mono text-[10px] text-muted-foreground">
          Aynı sektörde güçlü kalan ek sinyaller; ana listeye sığmayan alternatifler.
        </span>
      </div>

      <div className="flex flex-wrap gap-2">
        {groups.map(([sector, rows]) => (
          <div
            key={sector}
            className="min-w-[180px] rounded-md border border-border/70 bg-card/60 px-2.5 py-2"
          >
            <div className="mb-2 flex items-center justify-between gap-2">
              <span className="font-mono text-[10px] font-semibold uppercase tracking-wide text-foreground">
                {sector} ({rows.length})
              </span>
              <span className="font-mono text-[9px] text-muted-foreground">
                sektör içi alternatif
              </span>
            </div>

            <div className="flex flex-wrap gap-1.5">
              {rows.map((pick) => (
                <Link
                  key={pick.symbol}
                  to="/stocks/$symbol"
                  params={{ symbol: pick.symbol }}
                  className="inline-flex items-center gap-1.5 rounded-full border border-border bg-background/80 px-2 py-1 font-mono text-[10px] hover:border-accent"
                >
                  <span className="font-semibold text-foreground">{pick.symbol}</span>
                  <span className={cn('font-bold', scoreColor(pick.combined_score))}>
                    {Math.round(pick.combined_score)}
                  </span>
                </Link>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
