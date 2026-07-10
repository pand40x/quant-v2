import { AlgorithmIcon, algorithmColor } from '@/components/AlgorithmIcon'
import {
  type FactorMeta,
  OBSERVABILITY_FACTORS,
  SCORING_FACTORS,
  firstFailingGate,
  isFactorRelevantForSector,
  scoreVerdict,
} from '@/lib/factorCatalog'
import { cn, scoreColor } from '@/lib/format'
import { vetoBadgeClasses, vetoInfo } from '@/lib/vetos'
import type { SignalRow } from '@/lib/api'

/* Factor metadata (labels, gates, plain-language verdicts) lives in the shared
   SSOT catalog (lib/factorCatalog.ts) so this view and the Monitor waterfall can
   never drift. This file owns only the stock-detail presentation. */

function scoreCategoryLabel(score: number): string {
  if (score >= 85) return 'Çok güçlü'
  if (score >= 70) return 'Güçlü'
  if (score >= 55) return 'Orta-üst'
  if (score >= 40) return 'Orta'
  if (score >= 25) return 'Zayıf'
  return 'Çok zayıf'
}

function combinedVerdictExplanation(label: string, score: number, coverage: { scored: number; total: number }): string {
  const cat = scoreCategoryLabel(score)
  const action = label === 'STRONG_BUY' ? 'Yüksek kanaatli alım adayı'
    : label === 'BUY' ? 'Alım adayı'
    : label === 'HOLD' ? 'İzlemede tut'
    : 'Mevcutsa azalt / yenisi alma'
  const coverageNote = coverage.scored < coverage.total
    ? ` Dikkat: ${coverage.total} üretim algoritmasından sadece ${coverage.scored} tanesi puan üretti — ${coverage.total - coverage.scored} algoritma gate'i geçemedi. Eksik faktörler sıfır katkı sayılır; payda tüm üretim ağırlıklarını korur.`
    : ''
  return `${cat} skor → ${action}. Karar tek başına bu sayıya göre değil, alt-skorların hangilerinin yüksek olduğuna göre verilmeli.${coverageNote}`
}

/* ──────────────────────────────────────────────────────────────────────────
   ROW + SECTION + BADGE COMPONENTS
   ────────────────────────────────────────────────────────────────────────── */

function AlgoRow({
  slot,
  score,
  features,
}: {
  slot: FactorMeta
  score: number | undefined
  features: Record<string, unknown>
}) {
  const hasScore = score !== undefined && score !== null && Number.isFinite(score)
  const verdict = hasScore ? scoreVerdict(score!) : null
  const plain = verdict ? slot.plain[verdict] : null

  // For missing scores, try to explain WHICH gate failed using features.
  const missingExplanation = hasScore
    ? null
    : (slot.gates.length > 0 ? firstFailingGate(features, slot.gates) : null) ?? slot.fallbackMissingNote

  return (
    <div className={cn(
      'rounded border bg-background/50 p-2',
      hasScore ? 'border-border/40' : 'border-border/20 opacity-70',
    )}>
      <div className="flex items-center gap-2">
        <span className="flex w-44 items-center gap-2 font-mono text-xs text-muted-foreground">
          <AlgorithmIcon
            slug={slot.key}
            size={14}
            className={algorithmColor(slot.key)}
            withTitle={false}
          />
          <span className="truncate">{slot.label}</span>
        </span>
        <div className="h-2 flex-1 overflow-hidden rounded-full bg-muted">
          {hasScore && (
            <div
              className={cn(
                'h-full',
                score! >= 75 ? 'bg-pos' : score! >= 60 ? 'bg-pos-soft' : score! >= 45 ? 'bg-muted-foreground' : 'bg-neg-soft'
              )}
              style={{ width: `${score!}%` }}
            />
          )}
        </div>
        <span className="w-14 text-right font-mono text-xs tabular">
          {hasScore ? (
            <>{Math.round(score!)} <span className="text-muted-foreground/60">{scoreCategoryLabel(score!).split(' ')[0]}</span></>
          ) : (
            <span className="text-muted-foreground/40">—</span>
          )}
        </span>
      </div>
      <p className={cn(
        'ml-46 mt-1 pl-2 font-mono text-[10px] leading-snug',
        hasScore ? 'text-foreground/70' : 'text-muted-foreground/60 italic',
      )}>
        → {plain ?? missingExplanation}
      </p>
    </div>
  )
}

function Section({
  title,
  hint,
  slots,
  scores,
  features,
  sector,
}: {
  title: string
  hint: string
  slots: FactorMeta[]
  scores: Record<string, number>
  features: Record<string, unknown>
  sector: string | null | undefined
}) {
  const relevantSlots = slots.filter((s) => isFactorRelevantForSector(s.sectorGate, sector))
  if (relevantSlots.length === 0) return null
  return (
    <div className="space-y-2">
      <div className="flex items-baseline justify-between border-b border-border/30 pb-1">
        <h4 className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground">
          {title}
        </h4>
        <span className="font-mono text-[10px] text-muted-foreground/60">{hint}</span>
      </div>
      <div className="space-y-2">
        {relevantSlots.map((slot) => (
          <AlgoRow
            key={slot.key}
            slot={slot}
            score={scores[slot.key]}
            features={features}
          />
        ))}
      </div>
    </div>
  )
}

function ScoringCoverageBadge({ scored, total }: { scored: number; total: number }) {
  const ratio = scored / total
  const tone = ratio >= 0.999 ? 'pos'
    : ratio >= 0.66 ? 'warn'
    : ratio >= 0.33 ? 'mid'
    : 'neg'
  const colors: Record<typeof tone, string> = {
    pos: 'border-pos/40 bg-pos/10 text-pos',
    warn: 'border-amber-400/40 bg-amber-400/10 text-amber-200',
    mid: 'border-orange-400/40 bg-orange-400/10 text-orange-200',
    neg: 'border-neg/40 bg-neg/10 text-neg',
  }
  const note = ratio >= 0.999 ? 'tam destek'
    : ratio >= 0.66 ? 'kısmi destek'
    : ratio >= 0.33 ? 'tek-algo destek'
    : 'desteksiz'
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-[10px]',
        colors[tone],
      )}
      title={`${scored}/${total} üretim algoritması puan üretti — combined_score yalnızca puanlayan algolardan hesaplandı.`}
    >
      {scored}/{total} algo · {note}
    </span>
  )
}

/* ──────────────────────────────────────────────────────────────────────────
   ROOT
   ────────────────────────────────────────────────────────────────────────── */

export default function ScoreBreakdown({ signal }: { signal: SignalRow }) {
  const scores = signal.scores ?? {}
  const features = (signal.features ?? {}) as Record<string, unknown>

  // Compute production scoring coverage (how many of the scoring_algos
  // actually produced a score for this symbol).
  const scoringSlotsForSector = SCORING_FACTORS.filter((s) =>
    isFactorRelevantForSector(s.sectorGate, signal.sector),
  )
  const scoredCount = scoringSlotsForSector.filter((s) => {
    const v = scores[s.key]
    return v !== undefined && v !== null && Number.isFinite(v)
  }).length
  const coverage = { scored: scoredCount, total: scoringSlotsForSector.length }

  return (
    <div className="rounded border border-border bg-card p-4">
      <h3 className="mb-3 font-mono text-xs uppercase tracking-widest text-muted-foreground">
        Score Breakdown
      </h3>
      <div className="mb-2 flex flex-wrap items-baseline gap-3">
        <span className={cn('font-mono text-5xl font-bold tabular', scoreColor(signal.combined_score))}>
          {Math.round(signal.combined_score)}
        </span>
        <span className="font-mono text-sm text-muted-foreground">
          / 100 — {scoreCategoryLabel(signal.combined_score)}
        </span>
        <ScoringCoverageBadge scored={coverage.scored} total={coverage.total} />
      </div>
      <p className="mb-4 font-mono text-[11px] leading-snug text-foreground/80">
        {combinedVerdictExplanation(signal.label, signal.combined_score, coverage)}
      </p>

      <div className="space-y-5">
        <Section
          title="Üretim Skoru"
          hint="combined_score'a girer · 6 algoritma (momentum, trend, 52h, sektör, endeks-kırılım, residual momentum)"
          slots={SCORING_FACTORS}
          scores={scores}
          features={features}
          sector={signal.sector}
        />
        <Section
          title="Diagnostik / Observability"
          hint="combined_score'a girmez — karşılaştırma için"
          slots={OBSERVABILITY_FACTORS}
          scores={scores}
          features={features}
          sector={signal.sector}
        />
      </div>

      {signal.veto_reasons.length > 0 && (
        <div className="mt-5 space-y-1.5">
          <h4 className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
            Uyarılar / Vetolar ({signal.veto_reasons.length})
          </h4>
          <ul className="space-y-1">
            {signal.veto_reasons.map((v) => {
              const info = vetoInfo(v)
              return (
                <li
                  key={v}
                  className={cn(
                    'rounded px-2 py-1.5 font-mono text-[10px] leading-snug',
                    vetoBadgeClasses(info.severity)
                  )}
                >
                  <span className="font-semibold">⚠ {info.label}</span>
                  <span className="ml-2 opacity-80">{info.title}</span>
                </li>
              )
            })}
          </ul>
        </div>
      )}
    </div>
  )
}
