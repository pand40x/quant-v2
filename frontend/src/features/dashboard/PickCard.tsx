import { Link } from '@tanstack/react-router'
import { useQueryClient } from '@tanstack/react-query'

import { AlgorithmIcon, algorithmColor } from '@/components/AlgorithmIcon'
import { fetchStockHistory } from '@/lib/api'
import { cn, formatNumber, formatPct, formatTryAmount, labelColor, scoreColor } from '@/lib/format'
import { vetoBadgeClasses, vetoInfo } from '@/lib/vetos'
import SignalHealthBadge from './SignalHealthBadge'
import type { SignalRow } from '@/lib/api'

const ALGO_LABELS: Record<string, string> = {
  momentum: 'MOM',
  mean_rev: 'MR',
  vol_filter: 'VOL',
  fscore: 'F',
  bank_fscore: 'BNK',
  insurance_fscore: 'SİG',
  regime: 'REG',
  analyst: 'ANL',
}

function convictionBorderColor(score: number): string {
  if (score >= 75) return 'border-l-pos'
  if (score >= 60) return 'border-l-pos-soft'
  if (score >= 45) return 'border-l-warn'
  return 'border-l-neg'
}

function buildNarrative(pick: SignalRow): string {
  // Plain-Turkish summary of the strongest signal contributors. Prefer
  // intuitive phrasing over raw indicator names — this card is the user's
  // first read; full technical detail is one click away on /stocks/SYMBOL.
  const parts: string[] = []
  const rsi = pick.features.rsi
  const atrPct = pick.features.atr_pct
  const mom = pick.features.mom_12_1
  const fscore = pick.features.fscore

  if (mom !== undefined && mom > 0.2) {
    parts.push(`Yıllık +%${(mom * 100).toFixed(0)} trend`)
  } else if (mom !== undefined && mom < -0.1) {
    parts.push(`Yıllık %${(mom * 100).toFixed(0)} (zayıf)`)
  }
  if (rsi !== undefined) {
    if (rsi < 35) parts.push(`aşırı satılmış (RSI ${rsi.toFixed(0)})`)
    else if (rsi > 70) parts.push(`aşırı alınmış (RSI ${rsi.toFixed(0)})`)
  }
  if (atrPct !== undefined && atrPct > 0.06) {
    parts.push(`yüksek oynaklık %${(atrPct * 100).toFixed(1)}`)
  }
  if (fscore !== undefined && fscore >= 7) {
    parts.push(`bilanço sağlam ${Math.round(fscore)}/9`)
  } else if (fscore !== undefined && fscore < 4) {
    parts.push(`bilanço zayıf ${Math.round(fscore)}/9`)
  }

  return parts.join(' · ')
}

function turkishLabel(label: string): string {
  switch (label) {
    case 'STRONG_BUY': return 'GÜÇLÜ AL'
    case 'BUY': return 'AL'
    case 'HOLD': return 'TUT'
    case 'AVOID': return 'UZAK DUR'
    default: return label
  }
}

export default function PickCard({ pick }: { pick: SignalRow }) {
  const queryClient = useQueryClient()
  const activeAlgos = Object.entries(pick.scores)
    .filter(([, v]) => v > 50)
    .map(([k]) => ({ slug: k, label: ALGO_LABELS[k] ?? k.slice(0, 3).toUpperCase() }))

  const narrative = buildNarrative(pick)

  function prefetchDetail() {
    // Prime the stock-detail history query so when the user clicks through
    // the chart is already painted. staleTime: 30s aligns with the backend
    // cache TTL — no point fetching twice within that window.
    queryClient.prefetchQuery({
      queryKey: ['stock-history', pick.symbol, 180],
      queryFn: () => fetchStockHistory(pick.symbol, 180),
      staleTime: 30_000,
    })
  }

  const ariaLabel =
    `${pick.symbol} detayını aç — ${turkishLabel(pick.label)}, skor ${Math.round(pick.combined_score)}`

  return (
    <Link
      to="/stocks/$symbol"
      params={{ symbol: pick.symbol }}
      onMouseEnter={prefetchDetail}
      onFocus={prefetchDetail}
      aria-label={ariaLabel}
      className={cn(
        'block flex-shrink-0 rounded-md border border-l-4 border-border bg-card px-3 py-3 hover:border-accent w-56',
        convictionBorderColor(pick.combined_score)
      )}
    >
      <div className="flex items-baseline justify-between">
        <div>
          <span className="font-mono text-base font-bold tracking-wider">{pick.symbol}</span>
          {pick.sector && (
            <span className="ml-2 font-mono text-[9px] uppercase tracking-wide text-muted-foreground">
              {pick.sector}
            </span>
          )}
        </div>
        <span className={cn('font-mono text-2xl font-bold', scoreColor(pick.combined_score))}>
          {Math.round(pick.combined_score)}
        </span>
      </div>
      <div className="mt-1 flex items-center gap-2">
        <span className={cn('rounded px-1.5 py-0.5 font-mono text-[10px]', labelColor(pick.label))}>
          {turkishLabel(pick.label)}
        </span>
        {pick.health && <SignalHealthBadge health={pick.health} />}
      </div>
      <div className="mt-2 flex items-baseline gap-3 font-mono text-xs">
        <span className="tabular text-foreground">{formatTryAmount(pick.last_price)}</span>
        {pick.return_1d != null && (
          <span className={cn('tabular text-[10px]', pick.return_1d > 0 ? 'text-pos' : 'text-neg-soft')}>
            bugün {formatPct(pick.return_1d)}
          </span>
        )}
      </div>
      {pick.suggested_allocation_pct != null && pick.suggested_allocation_pct > 0 && (
        <div
          className="mt-1 font-mono text-[10px] tabular text-accent"
          title="Bugünkü picks içindeki score-ağırlıklı portföy payı. 24 aylık backtest, equal-weight'e göre +5.66pp CAGR. Yüksek skorlu pick'ler daha çok pay alır."
        >
          🎯 Picks içi pay: %{(pick.suggested_allocation_pct * 100).toFixed(1)}
        </div>
      )}
      {pick.suggested_position_pct != null && pick.suggested_position_pct > 0 && (
        <div
          className={cn(
            'mt-1 font-mono text-[10px] tabular',
            pick.suggested_position_pct > 0.05 ? 'text-foreground/80' : 'text-muted-foreground'
          )}
          title="Risk-bazlı tekil pozisyon tavanı (conviction × oynaklık × rejim). Picks-içi paydan bağımsız bir risk sınırı."
        >
          📊 Risk tavanı: %{(pick.suggested_position_pct * 100).toFixed(1)}
        </div>
      )}
      {pick.return_5d != null && (
        <div className="mt-1 font-mono text-[10px] tabular text-muted-foreground">
          5 günlük{' '}
          <span className={cn(pick.return_5d > 0 ? 'text-pos-soft' : 'text-neg-soft')}>
            {formatPct(pick.return_5d)}
          </span>
        </div>
      )}
      {pick.stop_loss != null && (
        <div className="font-mono text-[10px] tabular text-muted-foreground" title="Kayıp-durdur seviyesi: bu fiyatın altına düşerse pozisyonu kapat">
          🛡 stop ₺{formatNumber(pick.stop_loss)}
        </div>
      )}
      {pick.take_profit != null && (
        <div className="font-mono text-[10px] tabular text-muted-foreground" title="Kâr alma seviyesi: bu fiyata ulaşırsa pozisyonun bir kısmını kapat">
          🎯 hedef ₺{formatNumber(pick.take_profit)}
        </div>
      )}
      {narrative && (
        <p className="mt-2 font-mono text-[10px] leading-snug text-muted-foreground line-clamp-2">
          {narrative}
        </p>
      )}
      <div className="mt-2 flex flex-wrap gap-1">
        {activeAlgos.map((a) => (
          <span
            key={a.slug}
            className={cn(
              'inline-flex items-center gap-1 rounded bg-muted/40 px-1.5 py-0.5 font-mono text-[9px]',
              algorithmColor(a.slug)
            )}
          >
            <AlgorithmIcon slug={a.slug} size={11} withTitle={false} />
            {a.label}
          </span>
        ))}
      </div>
      {pick.veto_reasons.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1" title="Detay için karta tıklayın">
          {pick.veto_reasons.slice(0, 2).map((v) => {
            const info = vetoInfo(v)
            return (
              <span
                key={v}
                className={cn(
                  'inline-flex items-center rounded px-1.5 py-0.5 font-mono text-[9px]',
                  vetoBadgeClasses(info.severity)
                )}
              >
                ⚠ {info.label}
              </span>
            )
          })}
          {pick.veto_reasons.length > 2 && (
            <span className="font-mono text-[9px] text-muted-foreground">
              +{pick.veto_reasons.length - 2}
            </span>
          )}
        </div>
      )}
    </Link>
  )
}
