import { useMemo, useState } from 'react'
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  SortingState,
  useReactTable,
} from '@tanstack/react-table'
import { Link } from '@tanstack/react-router'
import { useQueryClient } from '@tanstack/react-query'

import BreakdownBar from './BreakdownBar'
import FilterBar from './FilterBar'
import SignalHealthBadge from './SignalHealthBadge'
import { AlgorithmIcon, algorithmColor } from '@/components/AlgorithmIcon'
import InfoTooltip from '@/components/InfoTooltip'
import { useAllSignals } from '@/hooks/useScanner'
import { useWatchlist } from '@/hooks/useWatchlist'
import { cn, formatNumber, formatPct, formatTryAmount, labelColor, scoreColor } from '@/lib/format'
import { DEFAULT_STRATEGY_ID, fetchStockHistory } from '@/lib/api'
import type { Label, SignalRow, StrategyId } from '@/lib/api'

function SymbolLink({ symbol }: { symbol: string }) {
  const qc = useQueryClient()
  const prefetch = () => {
    qc.prefetchQuery({
      queryKey: ['stock-history', symbol, 180],
      queryFn: () => fetchStockHistory(symbol, 180),
      staleTime: 30_000,
    })
  }
  return (
    <Link
      to="/stocks/$symbol"
      params={{ symbol }}
      onMouseEnter={prefetch}
      onFocus={prefetch}
      className="font-mono font-semibold tracking-wider text-foreground hover:text-accent"
    >
      {symbol}
    </Link>
  )
}

function AlgoHeader({ slug, label, tip }: { slug: string; label: string; tip: string }) {
  return (
    <span className="inline-flex items-center gap-1">
      <AlgorithmIcon slug={slug} size={12} className={algorithmColor(slug)} withTitle={false} />
      {label}
      <InfoTooltip text={tip} />
    </span>
  )
}

function HeaderWithTip({ label, tip }: { label: string; tip: string }) {
  return (
    <span className="inline-flex items-center">
      {label}
      <InfoTooltip text={tip} />
    </span>
  )
}

const ch = createColumnHelper<SignalRow>()

function renderChange(v: number | null | undefined) {
  if (v === null || v === undefined) return <span className="text-muted-foreground">—</span>
  return (
    <span
      className={cn(
        'tabular font-mono text-xs',
        v > 0 ? 'text-pos' : v < 0 ? 'text-neg-soft' : 'text-muted-foreground'
      )}
    >
      {formatPct(v)}
    </span>
  )
}

const columns = [
  ch.accessor('symbol', {
    header: 'Sembol',
    cell: (info) => <SymbolLink symbol={info.getValue()} />,
  }),
  ch.accessor('sector', {
    header: 'Sektör',
    cell: (info) => (
      <span className="font-mono text-[10px] uppercase tracking-wide text-muted-foreground">
        {info.getValue() ?? '—'}
      </span>
    ),
  }),
  ch.accessor('last_price', {
    header: 'Son Fiyat',
    cell: (info) => <span className="tabular font-mono">{formatTryAmount(info.getValue())}</span>,
  }),
  ch.accessor('return_1d', {
    header: () => <HeaderWithTip label="1g" tip="Son işlem gününe göre değişim (yüzde)." />,
    cell: (info) => renderChange(info.getValue()),
  }),
  ch.accessor('return_5d', {
    header: () => <HeaderWithTip label="5g" tip="Son 5 işlem gününe göre değişim." />,
    cell: (info) => renderChange(info.getValue()),
  }),
  ch.accessor('return_1m', {
    header: () => <HeaderWithTip label="1ay" tip="Son ~22 işlem gününe göre değişim (yaklaşık 1 ay)." />,
    cell: (info) => renderChange(info.getValue()),
  }),
  ch.accessor('combined_score', {
    header: () => (
      <HeaderWithTip
        label="Skor"
        tip="6 algoritmanın birleşik puanı (0-100). 75+ Çok güçlü, 60-75 Güçlü, 45-60 Orta, <45 Zayıf. Yüksek skor = daha fazla sinyal aynı yönde."
      />
    ),
    cell: (info) => (
      <span className={cn('font-mono font-bold tabular', scoreColor(info.getValue()))}>
        {Math.round(info.getValue())}
      </span>
    ),
  }),
  ch.display({
    id: 'breakdown',
    header: () => (
      <HeaderWithTip
        label="Alt-skorlar"
        tip="Sinyalde bulunan aktif algoritma skorlarının görsel özeti. Yeşil = güçlü onay, kırmızı = çelişki, gri = nötr."
      />
    ),
    cell: ({ row }) => {
      const s = row.original.scores
      const preferred = [
        // 6 scoring faktör önce (Faz 5); sonra gözlem faktörleri
        'momentum', 'trend_leaders', 'fifty_two_week', 'sector_rotation_short',
        'relative_breakout_vs_index', 'residual_momentum',
        'momentum_acceleration', 'mean_rev', 'short_momentum_3_1',
        'vol_filter', 'fscore', 'bank_fscore', 'insurance_fscore', 'analyst',
        'volume_breakout', 'low_risk_momentum', 'quality_value_momentum',
      ]
      const arr = preferred
        .filter((k) => s[k] !== undefined)
        .map((k) => s[k])
        .slice(0, 6)
      return <BreakdownBar scores={arr} />
    },
  }),
  ch.accessor('label', {
    header: 'Karar',
    cell: (info) => (
      <span className={cn('rounded px-1.5 py-0.5 font-mono text-[10px]', labelColor(info.getValue()))}>
        {turkishLabel(info.getValue())}
      </span>
    ),
  }),
  ch.display({
    id: 'health',
    header: 'Sağlık',
    cell: ({ row }) =>
      row.original.health ? <SignalHealthBadge health={row.original.health} /> : null,
  }),
  ch.accessor((row) => row.scores.momentum ?? null, {
    id: 'momentum',
    header: () => (
      <AlgoHeader
        slug="momentum"
        label="Trend"
        tip="12 ay momentum (Jegadeesh-Titman 1993). Yüksek = son 12 ayda emsallerinden güçlü trend. BIST100 evreninde sıralama yapılır."
      />
    ),
    cell: (info) => (
      <span className="tabular font-mono text-xs">
        {info.getValue() !== null ? Math.round(info.getValue()!) : '—'}
      </span>
    ),
  }),
  ch.accessor((row) => row.scores.mean_rev ?? null, {
    id: 'mean_rev',
    header: () => (
      <AlgoHeader
        slug="mean_rev"
        label="Geri-Dön"
        tip="Mean-Reversion: aşırı satılmış hisselerin geri dönme eğilimi. RSI + 20 günlük Z-skoru. Yüksek = aşırı satım fırsatı."
      />
    ),
    cell: (info) => (
      <span className="tabular font-mono text-xs">
        {info.getValue() !== null ? Math.round(info.getValue()!) : '—'}
      </span>
    ),
  }),
  ch.accessor((row) => row.scores.vol_filter ?? null, {
    id: 'vol_filter',
    header: () => (
      <AlgoHeader
        slug="vol_filter"
        label="Oynaklık"
        tip="ATR-bazlı oynaklık filtresi. Yüksek = sakin / kontrollü. Düşük = volatil / riskli. Veto rolü: aşırı volatil hisseler kararı kısar."
      />
    ),
    cell: (info) => (
      <span className="tabular font-mono text-xs">
        {info.getValue() !== null ? Math.round(info.getValue()!) : '—'}
      </span>
    ),
  }),
  ch.accessor((row) => row.scores.fscore ?? null, {
    id: 'fscore',
    header: () => (
      <AlgoHeader
        slug="fscore"
        label="Bilanço"
        tip="Piotroski F-Score: 9 kriterlik bilanço kalitesi (kârlılık+kaldıraç+verimlilik). 7+ sağlam, <5 zayıf. Bankalar farklı bilanço yapısı nedeniyle dışlanır."
      />
    ),
    cell: (info) => (
      <span className="tabular font-mono text-xs">
        {info.getValue() !== null ? Math.round(info.getValue()!) : '—'}
      </span>
    ),
  }),
  ch.accessor('stop_loss', {
    header: () => (
      <HeaderWithTip
        label="Stop ₺"
        tip="Önerilen kayıp-durdur seviyesi (son fiyat − 2.5×ATR). Bu seviyenin altına düşerse normal oynaklığın çok ötesinde hareket var demektir → pozisyonu kapat."
      />
    ),
    cell: (info) =>
      info.getValue() !== null ? (
        <span className="tabular font-mono text-xs text-muted-foreground">
          {formatNumber(info.getValue())}
        </span>
      ) : (
        <span className="text-muted-foreground">—</span>
      ),
  }),
]

function turkishLabel(label: string): string {
  switch (label) {
    case 'STRONG_BUY': return 'GÜÇLÜ AL'
    case 'BUY': return 'AL'
    case 'HOLD': return 'TUT'
    case 'AVOID': return 'UZAK DUR'
    default: return label
  }
}

export default function ScannerTable({ strategyId = DEFAULT_STRATEGY_ID }: { strategyId?: StrategyId } = {}) {
  const [minScore, setMinScore] = useState(0)
  const [label, setLabel] = useState<Label | null>(null)
  const [watchlistOnly, setWatchlistOnly] = useState(false)
  const [sorting, setSorting] = useState<SortingState>([{ id: 'combined_score', desc: true }])

  // Shared scanner snapshot — same cache entry used by stock-detail
  // (useStockSignal). Filtering is done client-side so toggling filters
  // does not retrigger a fetch. Strategy id is part of the cache key, so
  // toggling between Combined / Unified refetches once per strategy.
  const { data, isLoading, isError } = useAllSignals({ strategyId })
  const watchlist = useWatchlist()
  const watchlistSet = useMemo(
    () => new Set(watchlist.data?.symbols ?? []),
    [watchlist.data]
  )

  const rows = useMemo(() => {
    const all = data?.rows ?? []
    return all.filter((r) => {
      if (r.combined_score < minScore) return false
      if (label && r.label !== label) return false
      if (watchlistOnly && !watchlistSet.has(r.symbol)) return false
      return true
    })
  }, [data, minScore, label, watchlistOnly, watchlistSet])

  const table = useReactTable({
    data: rows,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  })

  return (
    <section>
      <FilterBar
        minScore={minScore}
        label={label}
        watchlistOnly={watchlistOnly}
        onMinScoreChange={setMinScore}
        onLabelChange={setLabel}
        onWatchlistOnlyChange={setWatchlistOnly}
      />
      <div className="px-6 py-4">
        {isLoading && <div className="text-xs text-muted-foreground">loading...</div>}
        {isError && <div className="text-xs text-neg-soft">Veriler yüklenemedi.</div>}
        {data && rows.length === 0 && (
          <div className="text-xs text-muted-foreground">
            Filtreye uyan sonuç yok ({data.date ?? 'data yok'}).
          </div>
        )}
        {data && rows.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead>
                {table.getHeaderGroups().map((hg) => (
                  <tr key={hg.id} className="border-b border-border">
                    {hg.headers.map((h) => {
                      const sorted = h.column.getIsSorted() as 'asc' | 'desc' | false
                      const canSort = h.column.getCanSort()
                      const ariaSort: 'ascending' | 'descending' | 'none' = sorted
                        ? sorted === 'asc'
                          ? 'ascending'
                          : 'descending'
                        : 'none'
                      return (
                        <th
                          key={h.id}
                          onClick={h.column.getToggleSortingHandler()}
                          aria-sort={canSort ? ariaSort : undefined}
                          className="cursor-pointer whitespace-nowrap px-2 py-1 text-left font-mono text-[10px] uppercase tracking-widest text-muted-foreground hover:text-foreground"
                        >
                          {flexRender(h.column.columnDef.header, h.getContext())}
                          {{ asc: ' ↑', desc: ' ↓' }[sorted as string] ?? ''}
                        </th>
                      )
                    })}
                  </tr>
                ))}
              </thead>
              <tbody>
                {table.getRowModel().rows.map((row) => (
                  <tr key={row.id} className="border-b border-border/40 hover:bg-card">
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id} className="whitespace-nowrap px-2 py-1.5">
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  )
}
