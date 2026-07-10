import { useEffect, useState } from 'react'

import InfoTooltip from '@/components/InfoTooltip'
import { usePicks } from '@/hooks/usePicks'
import { cn, formatAgeTr } from '@/lib/format'
import { DEFAULT_STRATEGY_ID } from '@/lib/api'
import type { PicksSummary, SignalRow, StrategyId } from '@/lib/api'

import PickCard from './PickCard'
import SupplementalPicksGroups from './SupplementalPicksGroups'

export default function TopPicksBand({ strategyId = DEFAULT_STRATEGY_ID }: { strategyId?: StrategyId } = {}) {
  const { data, isLoading, isError } = usePicks(10, strategyId)
  const primaryPicks = data ? (data.primary_picks ?? data.picks) : []
  const supplementalPicks = data?.supplemental_picks ?? []
  const summary = data ? (data.summary ?? buildFallbackSummary(primaryPicks)) : null

  return (
    <section className="border-b border-border px-6 py-4">
      <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-baseline gap-2">
            <h2 className="font-mono text-sm font-semibold tracking-wide text-foreground">
              Bugünün Öne Çıkan Adayları
            </h2>
            <InfoTooltip text="Ana liste skor gücünü korurken sektör çeşitliliğini de gözetir. Ek güçlü adaylar aynı sektörde yoğunlaşan fakat hâlâ kuvvetli kalan alternatifleri gösterir." />
          </div>
          {summary && (
            <div className="mt-1 flex flex-wrap items-center gap-2 font-mono text-[10px] text-muted-foreground">
              <span>{summary.primary_count} ana aday · {summary.sector_count} sektör</span>
              {summary.supplemental_count > 0 && (
                <span className="rounded-full border border-border px-2 py-0.5 text-foreground">
                  +{summary.supplemental_count} ek güçlü aday
                </span>
              )}
              <span>Skor gücü korunur, ana liste sektör çeşitliliği gözetilerek dengelenir.</span>
            </div>
          )}
        </div>
        <FreshnessChip lastComputeAt={data?.last_compute_at ?? null} />
      </div>
      {isLoading && <div className="text-xs text-muted-foreground">Yükleniyor...</div>}
      {isError && (
        <div className="text-xs text-neg-soft">Veriler yüklenemedi.</div>
      )}
      {data && primaryPicks.length === 0 && (
        <div className="rounded border border-warn/30 bg-warn/5 p-3 font-mono text-xs leading-relaxed text-warn">
          Henüz aday yok. Bugünkü <strong>compute-signals</strong> job'ı henüz çalışmadı veya hiçbir hisse AL eşiğini aşamadı.
        </div>
      )}
      {data && primaryPicks.length > 0 && (
        <>
          <div className="mb-2 font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground">
            Ana adaylar
          </div>
          <div className="relative fade-right">
            <div className="scrollbar-thin flex gap-3 overflow-x-auto pb-2 pr-12">
              {primaryPicks.map((p) => (
                <PickCard key={p.symbol} pick={p} />
              ))}
            </div>
          </div>
          <SupplementalPicksGroups picks={supplementalPicks} />
        </>
      )}
    </section>
  )
}

function buildFallbackSummary(primaryPicks: SignalRow[]): PicksSummary {
  const sectorSet = new Set(primaryPicks.map((pick) => pick.sector?.trim() || 'Bilinmiyor'))
  return {
    primary_count: primaryPicks.length,
    supplemental_count: 0,
    sector_count: sectorSet.size,
    sector_distribution: {},
  }
}

function FreshnessChip({ lastComputeAt }: { lastComputeAt: string | null }) {
  const nowMs = useNowMs()
  if (!lastComputeAt) return null
  const ageMs = nowMs - new Date(lastComputeAt).getTime()
  const ageMin = Math.max(0, Math.floor(ageMs / 60_000))
  const tone =
    ageMin <= 30
      ? 'border-pos/30 bg-pos/5 text-pos'
      : ageMin <= 90
        ? 'border-warn/30 bg-warn/5 text-warn'
        : 'border-neg/30 bg-neg/5 text-neg-soft'
  return (
    <span
      title={`Son cron yazımı: ${new Date(lastComputeAt).toLocaleString('tr-TR')}`}
      className={cn(
        'ml-auto inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-[10px] leading-none',
        tone,
      )}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current opacity-80" />
      Son güncelleme: {formatAgeTr(lastComputeAt)} önce
    </span>
  )
}

function useNowMs(): number {
  const [nowMs, setNowMs] = useState(() => Date.now())
  useEffect(() => {
    const interval = window.setInterval(() => setNowMs(Date.now()), 60_000)
    return () => window.clearInterval(interval)
  }, [])
  return nowMs
}
