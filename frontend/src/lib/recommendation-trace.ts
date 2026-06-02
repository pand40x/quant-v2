type NullableNumber = number | null | undefined

export interface RecommendationTraceAggregate {
  n_unique_symbols?: number
  n_with_return: number
  avg_return: NullableNumber
  hit_rate: NullableNumber
  bench_beat_rate?: NullableNumber
  avg_bist_return?: NullableNumber
  bist_period_return: NullableNumber
  excess_vs_bist: NullableNumber
  n_stopped_out: number
}

export interface RecommendationTraceMaturity {
  n_distinct_dates: number
  oldest_signal_date: string | null
  newest_signal_date: string | null
  days_of_history: number
  is_mature: boolean
  maturity_threshold_days: number
}

export type RecommendationTraceTone = 'strong' | 'watch' | 'weak' | 'warming' | 'empty'

export interface RecommendationTraceMetric {
  label: string
  value: number | null
  display: string
  tone: 'pos' | 'mid' | 'neg' | 'muted'
}

export interface RecommendationTrace {
  tone: RecommendationTraceTone
  edgeScore: number
  maturityPct: number
  verdict: string
  subline: string
  metrics: RecommendationTraceMetric[]
}

export function buildRecommendationTrace({
  days,
  aggregate,
  data_maturity,
}: {
  days: number
  aggregate: RecommendationTraceAggregate | null | undefined
  data_maturity: RecommendationTraceMaturity | null | undefined
}): RecommendationTrace {
  if (!aggregate || aggregate.n_with_return === 0) {
    return {
      tone: 'empty',
      edgeScore: 0,
      maturityPct: 0,
      verdict: 'iz daha oluşmadı',
      subline: `${days} günlük pencerede ölçülebilir öneri getirisi yok.`,
      metrics: [
        metric('Edge', null),
        metric('Hit', null),
        metric('BIST farkı', null),
        metric('Olgunluk', null),
      ],
    }
  }

  const maturityPct = clamp01(
    data_maturity && data_maturity.maturity_threshold_days > 0
      ? data_maturity.days_of_history / data_maturity.maturity_threshold_days
      : 0,
  )
  const avgReturn = finiteOrNull(aggregate.avg_return)
  const excess = finiteOrNull(aggregate.excess_vs_bist)
  const hitRate = finiteOrNull(aggregate.hit_rate)
  const benchBeat = finiteOrNull(aggregate.bench_beat_rate)
  const avgBist = finiteOrNull(aggregate.avg_bist_return ?? aggregate.bist_period_return)

  const returnScore = normalize(avgReturn, -0.04, 0.12)
  const excessScore = normalize(excess, -0.04, 0.10)
  const hitScore = normalize(hitRate, 0.42, 0.68)
  const benchScore = normalize(benchBeat, 0.42, 0.68)
  const sampleScore = normalize(aggregate.n_unique_symbols ?? aggregate.n_with_return, 4, 20)
  const edgeScore = Math.round(
    100 *
      (returnScore * 0.2 +
        excessScore * 0.34 +
        hitScore * 0.18 +
        benchScore * 0.16 +
        sampleScore * 0.12),
  )

  const isMature = data_maturity?.is_mature ?? maturityPct >= 1
  const tone: RecommendationTraceTone = !isMature
    ? 'warming'
    : edgeScore >= 72 && (excess ?? 0) > 0
      ? 'strong'
      : edgeScore >= 48
        ? 'watch'
        : 'weak'

  const symbols = aggregate.n_unique_symbols ?? aggregate.n_with_return
  const verdict =
    tone === 'warming'
      ? 'iz ısınma döneminde'
      : tone === 'strong'
        ? 'iz pozitif ve BIST üstü'
        : tone === 'watch'
          ? 'iz karışık ama izlenebilir'
          : 'iz zayıf; disiplin öne geçsin'
  const subline =
    tone === 'warming'
      ? `${data_maturity?.days_of_history ?? 0}/${data_maturity?.maturity_threshold_days ?? 7} gün olgunluk · erken sinyal, hüküm vermek için kısa.`
      : `${days}g izde ${symbols} tekil hisse · ortalama ${formatSignedPct(avgReturn)} · BIST farkı ${formatSignedPct(excess)}.`

  return {
    tone,
    edgeScore,
    maturityPct,
    verdict,
    subline,
    metrics: [
      metric('Edge', edgeScore / 100, `${edgeScore}/100`, tone === 'strong' ? 'pos' : tone === 'weak' ? 'neg' : 'mid'),
      metric('Hit', hitRate),
      metric('BIST farkı', excess),
      metric('Olgunluk', maturityPct, `${Math.round(maturityPct * 100)}%`, maturityPct >= 1 ? 'pos' : 'mid'),
      metric('İzlenen', symbols / 100, String(symbols), symbols >= 12 ? 'pos' : symbols >= 6 ? 'mid' : 'muted'),
      metric('BIST', avgBist),
    ],
  }
}

function metric(
  label: string,
  value: NullableNumber,
  display = formatSignedPct(value),
  tone?: RecommendationTraceMetric['tone'],
): RecommendationTraceMetric {
  const n = finiteOrNull(value)
  return {
    label,
    value: n,
    display,
    tone: tone ?? (n === null ? 'muted' : n > 0 ? 'pos' : n < 0 ? 'neg' : 'mid'),
  }
}

function finiteOrNull(value: NullableNumber): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

function normalize(value: NullableNumber, lo: number, hi: number): number {
  const n = finiteOrNull(value)
  if (n === null) return 0.5
  return clamp01((n - lo) / (hi - lo))
}

function clamp01(value: number): number {
  return Math.min(1, Math.max(0, value))
}

function formatSignedPct(value: NullableNumber): string {
  const n = finiteOrNull(value)
  if (n === null) return '-'
  const sign = n > 0 ? '+' : ''
  return `${sign}${(n * 100).toFixed(1)}%`
}
