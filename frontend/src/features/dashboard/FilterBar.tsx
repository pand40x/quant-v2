import InfoTooltip from '@/components/InfoTooltip'
import { cn } from '@/lib/utils'
import type { Label } from '@/lib/api'

type Props = {
  minScore: number
  label: Label | null
  watchlistOnly: boolean
  onMinScoreChange: (v: number) => void
  onLabelChange: (l: Label | null) => void
  onWatchlistOnlyChange: (v: boolean) => void
}

const LABELS: { value: Label | null; text: string }[] = [
  { value: null, text: 'TÜMÜ' },
  { value: 'STRONG_BUY', text: 'GÜÇLÜ AL' },
  { value: 'BUY', text: 'AL' },
  { value: 'HOLD', text: 'TUT' },
  { value: 'AVOID', text: 'UZAK DUR' },
]

export default function FilterBar({
  minScore,
  label,
  watchlistOnly,
  onMinScoreChange,
  onLabelChange,
  onWatchlistOnlyChange,
}: Props) {
  return (
    <div className="flex flex-wrap items-center gap-3 border-b border-border bg-card/40 px-6 py-2 font-mono text-xs">
      <span className="uppercase tracking-widest text-muted-foreground">Filtrele:</span>
      <label className="flex items-center gap-1">
        <span className="text-muted-foreground">Min. skor</span>
        <InfoTooltip text="Combined skoru bu rakam ve üstü olan hisseleri göster. 0=tümü, 60=alım adayları, 75=yüksek conviction." />
        <input
          type="number"
          min={0}
          max={100}
          value={minScore}
          onChange={(e) => onMinScoreChange(Number(e.target.value))}
          className="w-16 rounded border border-border bg-background px-1 py-0.5 tabular text-foreground"
        />
      </label>
      <div className="flex gap-1" role="group" aria-label="Karar etiketi filtresi">
        {LABELS.map((l) => {
          const isActive = label === l.value
          return (
            <button
              key={l.value ?? 'all'}
              type="button"
              onClick={() => onLabelChange(l.value)}
              aria-pressed={isActive}
              className={cn(
                'rounded border px-2 py-0.5 transition-colors',
                isActive
                  ? 'border-accent text-accent'
                  : 'border-border text-muted-foreground hover:text-foreground'
              )}
            >
              {l.text}
            </button>
          )
        })}
      </div>
      <button
        type="button"
        onClick={() => onWatchlistOnlyChange(!watchlistOnly)}
        aria-pressed={watchlistOnly}
        className={cn(
          'rounded border px-2 py-0.5 transition-colors',
          watchlistOnly
            ? 'border-accent bg-accent/10 text-accent'
            : 'border-border text-muted-foreground hover:text-foreground'
        )}
        title="Sadece izleme listemdeki sembolleri göster"
      >
        ★ İZLEME LİSTESİ
      </button>
    </div>
  )
}
