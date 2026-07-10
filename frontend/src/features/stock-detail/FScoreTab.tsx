import { cn } from '@/lib/format'
import type { SignalRow } from '@/lib/api'

const CRITERIA = [
  { id: 'c1_net_income_positive', label: 'Net income > 0' },
  { id: 'c2_ocf_positive', label: 'Operating cash flow > 0' },
  { id: 'c3_roa_up', label: 'ROA improved YoY' },
  { id: 'c4_ocf_gt_ni', label: 'OCF > Net income (low accruals; requires NI>0)' },
  { id: 'c5_debt_decreased', label: 'Long-term debt decreased YoY' },
  { id: 'c6_current_ratio_up', label: 'Current ratio improved YoY' },
  { id: 'c7_no_new_shares', label: 'No new shares issued' },
  { id: 'c8_gross_margin_up', label: 'Gross margin improved YoY' },
  { id: 'c9_asset_turnover_up', label: 'Asset turnover improved YoY' },
]

export default function FScoreTab({ signal }: { signal: SignalRow }) {
  const fscoreVal = signal.features.fscore_points
  const nEvaluated = signal.features.fscore_evaluated

  if (fscoreVal === undefined) {
    return (
      <div className="rounded border border-border bg-card p-4">
        <h3 className="mb-3 font-mono text-xs uppercase tracking-widest text-muted-foreground">
          Piotroski F-Score
        </h3>
        <div className="rounded border border-warn/40 bg-warn/10 p-3 font-mono text-xs text-warn">
          <p className="font-semibold">Bilanço verisi yok</p>
          <p className="mt-1 leading-snug">
            Bu hisse için dokuz kriterin tamamını besleyen point-in-time bilanço verisi yok.
            F-Score gözlem faktörüdür; eksikliği üretim birleşik skoruna bir kalite vetosu
            eklemez.
          </p>
          <p className="mt-2 text-foreground/80">
            <code className="rounded bg-muted px-1">python -m app.cli ingest-fundamentals</code>{' '}
            ile veri ingest'ini yenileyebilirsiniz.
          </p>
        </div>
      </div>
    )
  }

  const evaluable = nEvaluated ?? 9
  const qualityLabel =
    fscoreVal >= 7 ? 'Yüksek kalite (F ≥ 7)' : fscoreVal >= 5 ? 'Orta kalite' : 'Düşük kalite'

  return (
    <div className="rounded border border-border bg-card p-4">
      <h3 className="mb-3 font-mono text-xs uppercase tracking-widest text-muted-foreground">
        Piotroski F-Score
      </h3>
      <div className="mb-4 flex items-baseline gap-3">
        <span className="font-mono text-5xl font-bold tabular text-accent">
          {Math.round(fscoreVal)}
        </span>
        <span className="font-mono text-sm text-muted-foreground">
          / {evaluable}{evaluable < 9 ? ` (9 üzerinden ${evaluable} kriter değerlendirilebildi)` : ''}
        </span>
        <span
          className={cn(
            'ml-auto font-mono text-xs',
            fscoreVal / evaluable >= 7 / 9
              ? 'text-pos'
              : fscoreVal / evaluable >= 5 / 9
              ? 'text-warn'
              : 'text-neg-soft'
          )}
        >
          {qualityLabel}
        </span>
      </div>

      <h4 className="mb-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
        9 Kriter
      </h4>
      <ul className="space-y-1.5">
        {CRITERIA.map((c) => (
          <li key={c.id} className="flex items-center gap-2 font-mono text-xs">
            <span className="text-muted-foreground">○</span>
            <span className="text-foreground">{c.label}</span>
          </li>
        ))}
      </ul>
      <div className="mt-4 rounded border-l-2 border-accent bg-accent/5 p-3 font-mono text-[10px] text-foreground">
        <strong className="text-accent">Not:</strong> Bireysel kriter sonuçları (geçti/geçmedi)
        backend API'da ayrı ayrı dışarı verilmez; toplam puan yalnız dokuz kriterin tamamı
        değerlendirilebildiğinde üretilir. YoY karşılaştırması önceki yıllık filing'e göredir.
      </div>
    </div>
  )
}
