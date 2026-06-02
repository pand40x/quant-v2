/**
 * Shared hero shell used by every "monitor-style" surface (monitor /
 * advisor / portfolio / stocks/$symbol).
 *
 * Pattern (originally extracted from AdvisorHero):
 *   - rounded-2xl gradient card
 *   - tone-coded accent glow in the top-right corner
 *   - free-form children for the page-specific body
 *   - optional footer slot rendered with a top divider + monospaced bar
 *
 * Each surface decides what to put in `children` (a hero metric, a price
 * strip, a market-pulse score, etc.); only the chrome is shared.
 */
import type { ReactNode } from 'react'

import { cn } from '@/lib/format'

export type HeroGlowTone = 'pos' | 'neg' | 'warn' | 'accent' | 'neutral'

const GLOW_CLASS: Record<HeroGlowTone, string> = {
  pos: 'bg-pos/30',
  neg: 'bg-neg/30',
  warn: 'bg-warn/30',
  accent: 'bg-accent/30',
  neutral: 'bg-muted-foreground/15',
}

export function PageHero({
  glow = 'neutral',
  className,
  children,
  footer,
}: {
  glow?: HeroGlowTone
  className?: string
  children: ReactNode
  /** Optional info-bar rendered with `border-t` separator. */
  footer?: ReactNode
}) {
  return (
    <section
      className={cn(
        'relative overflow-hidden rounded-2xl border border-border bg-gradient-to-br from-card via-card to-card/40 p-5',
        className,
      )}
    >
      <div
        aria-hidden
        className={cn(
          'pointer-events-none absolute -right-20 -top-20 h-64 w-64 rounded-full blur-3xl opacity-30',
          GLOW_CLASS[glow],
        )}
      />
      <div className="relative">{children}</div>
      {footer && (
        <div className="relative mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-border/40 pt-2.5 font-mono text-[11px] text-muted-foreground">
          {footer}
        </div>
      )}
    </section>
  )
}

/** Small accent kicker rendered above the title — uppercase tracking-widest
 *  mono. Default tone is the positive accent (emerald), pass `tone` to
 *  override for a different section. */
export function PageHeroKicker({
  children,
  tone = 'text-pos',
}: {
  children: ReactNode
  tone?: string
}) {
  return (
    <p className={cn('font-mono text-[11px] uppercase tracking-widest', tone)}>
      {children}
    </p>
  )
}

/** Single bullet item for the footer info-bar (pos dot + label). */
export function PageHeroFooterItem({
  dot = true,
  children,
}: {
  dot?: boolean
  children: ReactNode
}) {
  return (
    <span className="inline-flex items-center gap-1.5">
      {dot && <span className="h-1.5 w-1.5 rounded-full bg-pos" />}
      {children}
    </span>
  )
}
