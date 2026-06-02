/**
 * Global app top-bar for monitor-style surfaces.
 *
 * One full-width, sticky bar used by every page. Title left, everything
 * else (nav + health + refresh + theme) collapsed to the right edge.
 * Lives in __root.tsx — pages don't render it themselves.
 *
 * Refresh hits `queryClient.invalidateQueries()` so every query on the
 * current page (and the ones cached for fast tab switches) refetches.
 * If a page wants page-specific behaviour it can still hook its own
 * isFetching state through useIsFetching.
 */
import { useIsFetching, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Moon, RefreshCw, Sun } from 'lucide-react'
import type { ReactNode } from 'react'

import { fetchHealth } from '@/lib/api'
import { PRODUCT_NAV_ITEMS } from '@/lib/productSurfaces'
import { useTheme } from '@/lib/monitor-ui'
import { cn } from '@/lib/format'

export function GlobalTopBar() {
  const [theme, toggleTheme] = useTheme()
  const queryClient = useQueryClient()
  const fetching = useIsFetching()
  const isRefreshing = fetching > 0

  const onRefresh = () => {
    queryClient.invalidateQueries()
  }

  return (
    <header className="sticky top-0 z-40 w-full border-b border-border bg-card shadow-sm">
      <div className="flex w-full items-center gap-4 px-4 py-3 sm:px-6">
        {/* Brand — left edge */}
        <div className="flex items-baseline gap-3">
          <h1 className="font-mono text-sm font-semibold tracking-wider">
            BIST Quant <span className="text-accent">Monitor</span>
          </h1>
          <span className="hidden font-mono text-[10px] uppercase tracking-widest text-muted-foreground md:inline">
            v0.1 · momentum_breakout
          </span>
        </div>

        {/* Right cluster — nav + health + refresh + theme. ml-auto pushes
            everything to the right edge of the viewport. */}
        <div className="ml-auto flex items-center gap-2">
          <nav className="hidden items-center gap-0.5 font-mono text-[10px] md:flex">
            {PRODUCT_NAV_ITEMS.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                title={item.title}
                className="rounded px-2 py-1 uppercase tracking-widest text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
                activeProps={{ className: 'bg-accent/15 text-accent' }}
              >
                {item.label}
              </Link>
            ))}
          </nav>

          <span className="hidden h-4 w-px bg-border md:block" />

          <HealthChip />
          <StaleChip />

          <button
            onClick={onRefresh}
            disabled={isRefreshing}
            className="inline-flex h-7 w-7 items-center justify-center rounded border border-border bg-background/50 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:opacity-50"
            title="Tüm aktif sorguları yenile"
          >
            <RefreshCw size={12} className={isRefreshing ? 'animate-spin' : undefined} />
          </button>
          <button
            onClick={toggleTheme}
            className="inline-flex h-7 w-7 items-center justify-center rounded border border-border bg-background/50 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
            title="Tema değiştir"
          >
            {theme === 'dark' ? <Sun size={12} /> : <Moon size={12} />}
          </button>
        </div>
      </div>
    </header>
  )
}

/** Live health probe rendered inline. Refetches every 60s. Cached under
 * 'monitor:health' so multiple chips on the same page deduplicate. */
function HealthChip() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['monitor:health'],
    queryFn: fetchHealth,
    refetchInterval: 60_000,
  })
  if (isLoading) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded border border-border bg-background/40 px-2 py-0.5 font-mono text-[10px] text-muted-foreground">
        <span className="h-1.5 w-1.5 rounded-full bg-muted-foreground/60 animate-pulse" />
        kontrol
      </span>
    )
  }
  if (isError || !data) {
    return (
      <span
        className="inline-flex items-center gap-1.5 rounded border border-neg/40 bg-neg/10 px-2 py-0.5 font-mono text-[10px] text-neg-soft"
        title="API erişilemiyor"
      >
        <span className="h-1.5 w-1.5 rounded-full bg-neg" />
        offline
      </span>
    )
  }
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded border border-pos/30 bg-pos/10 px-2 py-0.5 font-mono text-[10px] text-pos"
      title={`API ${data.status} · db_ping ${data.db_ping_ms.toFixed(1)}ms${data.last_ingest_ts ? ' · last ingest ' + data.last_ingest_ts : ''}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-pos" />
      {data.status}
    </span>
  )
}

function StaleChip() {
  const { data } = useQuery({
    queryKey: ['monitor:health'],
    queryFn: fetchHealth,
    refetchInterval: 60_000,
  })
  if (!data?.stale) return null
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded border border-warn/40 bg-warn/10 px-2 py-0.5 font-mono text-[10px] text-warn"
      title="Son ingest çok eski — daily compute job geç kaldı veya hata aldı"
    >
      ⚠ stale
    </span>
  )
}

/** Page-wide layout shell used by monitor-style routes. Provides the
 * outer container, max-width cap and consistent vertical padding. The
 * GlobalTopBar is rendered by __root.tsx, NOT here. */
export function MonitorPageShell({
  children,
  className,
}: {
  children: ReactNode
  className?: string
}) {
  return (
    <div className="min-h-[calc(100vh-56px)] bg-background text-foreground transition-colors">
      <div className={cn('mx-auto w-full max-w-[1640px] px-4 pb-12 pt-4 sm:px-6', className)}>
        {children}
      </div>
    </div>
  )
}
