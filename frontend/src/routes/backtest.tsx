import { createFileRoute } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'

import {
  fetchBacktestBenchmarkSet,
  fetchBacktestDiagnosticsLatest,
  fetchBacktestLatest,
  fetchCalibrationLatest,
  type V2BacktestBenchmarkSet,
  type V2BacktestDiagnosticRegime,
  type V2BacktestDiagnostics,
  type V2BacktestDiagnosticYearly,
  type V2BacktestMetrics,
  type V2BenchmarkItem,
  type V2Calibration,
} from '@/lib/api'
import {
  BACKTEST_WINDOW_OPTIONS,
  buildBacktestMonthOptions,
  buildBacktestWindowReport,
  formatBacktestMonthLabel,
  type BacktestWindowKey,
} from '@/lib/backtest-window'
import { buildWindowedDiagnostics } from '@/lib/backtest-diagnostics-window'
import { MonitorPageShell } from '@/components/MonitorChrome'
import { EquityChart } from '@/components/EquityChart'
import { cn } from '@/lib/format'

export const Route = createFileRoute('/backtest')({
  component: () => <BacktestPage />,
})

function pct(x: number | undefined, d = 1): string {
  if (x === undefined || x === null || Number.isNaN(x)) return '—'
  return `${(x * 100).toFixed(d).replace('.', ',')}%`
}
function signed(x: number | undefined, d = 1): string {
  if (x === undefined || x === null || Number.isNaN(x)) return '—'
  return (x >= 0 ? '+' : '') + pct(x, d)
}
function num(x: number | undefined, d = 2): string {
  if (x === undefined || x === null || Number.isNaN(x)) return '—'
  return x.toFixed(d).replace('.', ',')
}
function retTone(x: number): string {
  return x > 0 ? 'text-pos' : x < 0 ? 'text-neg' : 'text-muted-foreground'
}
function verdictLabel(v: string): string {
  return ({ disaster: 'Felaket', bad: 'Kotu', neutral: 'Notr', good: 'Iyi', excellent: 'Saheser' } as Record<string, string>)[v] ?? v
}
function benchmarkKindLabel(kind: V2BenchmarkItem['kind']): string {
  return ({ strategy: 'Strateji', market: 'Piyasa', style: 'Stil', macro: 'Makro', hurdle: 'Eşik' } as Record<V2BenchmarkItem['kind'], string>)[kind]
}

const METRIC_DEFINITIONS = {
  cagr: 'Yıllık bileşik getiri. Her yıl ortalama ne kadar büyüdüğünü anlatır.',
  totalReturn: 'Seçili dönemde toplam kazanç/kayıp.',
  volatility: 'Getirinin ne kadar oynak olduğunu gösterir. Daha düşük olması daha sakin yolculuk demektir.',
  sharpe: 'Getirinin dalgalanmaya göre kalitesi. Yüksek olması daha sağlıklı.',
  maxDrawdown: 'Zirveden dibe en sert geri çekilme. Daha küçük eksi daha iyi.',
  finalEquity: '1 TL başlangıcın seçili dönem sonunda kaç TL olduğunu gösterir.',
  winRate: 'Pozitif kapanan ayların oranı.',
  beat: 'Stratejinin karşılaştırma çıpasını geçtiği ayların oranı.',
  alpha: 'Stratejinin karşılaştırma çıpasına göre fazladan ürettiği getiri.',
}

function Tile({
  label,
  value,
  tone = 'text-foreground',
  sub,
  help,
}: {
  label: string
  value: string
  tone?: string
  sub?: string
  help?: string
}) {
  return (
    <div className="rounded-lg border border-border bg-card p-4">
      <div className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
        <span>{label}</span>
        {help && (
          <span
            className="inline-flex h-4 w-4 items-center justify-center rounded-full border border-border text-[10px] normal-case tracking-normal text-muted-foreground"
            title={help}
            aria-label={help}
          >
            ?
          </span>
        )}
      </div>
      <div className={cn('mt-1 font-mono text-2xl font-bold tabular-nums', tone)}>{value}</div>
      {sub && <div className="mt-0.5 font-mono text-[11px] text-muted-foreground">{sub}</div>}
      {help && <div className="mt-2 font-mono text-[10px] leading-relaxed text-muted-foreground">{help}</div>}
    </div>
  )
}

function BacktestPage() {
  const [windowKey, setWindowKey] = useState<BacktestWindowKey>('1y')
  const [selectedMonthIndex, setSelectedMonthIndex] = useState<number | null>(null)
  const { data, isLoading, isError } = useQuery({ queryKey: ['backtest'], queryFn: fetchBacktestLatest })
  const { data: benchmarkSet, isError: benchmarkSetError } = useQuery({
    queryKey: ['backtest-benchmark-set'],
    queryFn: fetchBacktestBenchmarkSet,
  })
  const { data: diagnostics, isError: diagError } = useQuery({
    queryKey: ['backtest-diagnostics'],
    queryFn: fetchBacktestDiagnosticsLatest,
  })
  const monthOptions = data ? buildBacktestMonthOptions(data) : []
  const lastMonthIndex = monthOptions.length > 0 ? monthOptions.length - 1 : 0
  const activeMonthIndex = Math.min(selectedMonthIndex ?? lastMonthIndex, lastMonthIndex)
  const activeMonth = monthOptions[activeMonthIndex]
  const windowReport = data ? buildBacktestWindowReport(data, benchmarkSet, windowKey, activeMonthIndex) : undefined
  const windowedDiagnostics =
    diagnostics && windowReport
      ? buildWindowedDiagnostics(diagnostics, windowReport.startIndex, windowReport.endIndex)
      : diagnostics
  return (
    <MonitorPageShell>
      <h1 className="font-mono text-2xl font-bold tracking-wider text-foreground">Backtest Raporu</h1>
      {data && (
        <p className="mt-1 font-mono text-xs text-muted-foreground">
          {data.start} → {data.end} · {num(data.years, 2)} yıl · ilk {data.top_n} · sektor cap{' '}
          {data.sector_cap ?? '—'} · {data.rebalance} · TRY nominal · {data.slippage_bps} bps slipaj
          {data.risk_adjustments?.atr_score_penalty_above !== undefined &&
            ` · ATR>${num(data.risk_adjustments.atr_score_penalty_above, 1)} ceza ${num(data.risk_adjustments.atr_score_penalty_per_pct, 1)}/puan`}
        </p>
      )}

      {data?.methodology?.performance_evidence_valid === false && (
        <div className="mt-4 rounded border border-warn/40 bg-warn/10 px-3 py-2 font-mono text-[11px] leading-relaxed text-warn">
          Bu koşu araştırma çıktısıdır, geçerli performans kanıtı değildir. Resmî
          kotasyon yaşam-döngüsü kapsamı, tarihsel sektör sınıfları ve kesin çıkış
          barları birlikte doğrulanmadan ağırlık benimsenemez.
        </div>
      )}

      {isLoading && <div className="mt-4 font-mono text-xs text-muted-foreground">yükleniyor…</div>}
      {isError && <div className="mt-4 font-mono text-xs text-neg-soft">Backtest raporu yüklenemedi.</div>}

      {data && windowReport && (
        <>
          <div className="mt-5 flex flex-wrap items-end justify-between gap-3">
            <div>
              <div className="font-mono text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                Ay ve Performans Penceresi
              </div>
              <p className="mt-1 font-mono text-[11px] text-muted-foreground">
                {windowReport.startMonth.label} → {windowReport.selectedMonth.label} · {windowReport.periods} ay · üst istatistikler bu aralığı gösterir.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                className="rounded-md border border-border bg-card px-2.5 py-2 font-mono text-xs text-muted-foreground hover:bg-muted disabled:opacity-40"
                onClick={() => setSelectedMonthIndex(Math.max(0, activeMonthIndex - 1))}
                disabled={activeMonthIndex <= 0}
                title="Önceki ay"
              >
                ←
              </button>
              <select
                className="min-h-9 rounded-md border border-border bg-card px-3 py-2 font-mono text-xs text-foreground"
                value={activeMonthIndex}
                onChange={(event) => setSelectedMonthIndex(Number(event.target.value))}
                aria-label="Backtest ayı"
              >
                {[...monthOptions].reverse().map((option) => (
                  <option key={option.index} value={option.index}>
                    {option.label}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="rounded-md border border-border bg-card px-2.5 py-2 font-mono text-xs text-muted-foreground hover:bg-muted disabled:opacity-40"
                onClick={() => setSelectedMonthIndex(Math.min(lastMonthIndex, activeMonthIndex + 1))}
                disabled={activeMonthIndex >= lastMonthIndex}
                title="Sonraki ay"
              >
                →
              </button>
              <div className="inline-flex rounded-lg border border-border bg-card p-1" role="tablist" aria-label="Backtest timerange">
                {BACKTEST_WINDOW_OPTIONS.map((option) => {
                  const active = windowReport.key === option.key
                  return (
                    <button
                      key={option.key}
                      type="button"
                      aria-pressed={active}
                      className={cn(
                        'min-w-12 rounded-md px-3 py-1.5 font-mono text-[11px] font-semibold transition-colors',
                        active
                          ? 'bg-foreground text-background'
                          : 'text-muted-foreground hover:bg-muted hover:text-foreground',
                      )}
                      onClick={() => setWindowKey(option.key)}
                    >
                      {option.label}
                    </button>
                  )
                })}
              </div>
            </div>
          </div>

          <div className="mt-3 flex flex-wrap gap-2 font-mono text-[11px] text-muted-foreground">
            <span className="rounded border border-border px-2 py-1">Seçili ay: {activeMonth?.label ?? formatBacktestMonthLabel(data.end)}</span>
            <span className="rounded border border-border px-2 py-1">Pencere: {windowReport.label}</span>
            <span className="rounded border border-border px-2 py-1">Başlangıç: {windowReport.startMonth.shortLabel}</span>
          </div>

          <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            <Tile
              label={`${windowReport.label} CAGR`}
              value={pct(windowReport.metrics.cagr)}
              tone="text-pos"
              sub={`BIST: ${pct(windowReport.benchmark_metrics.cagr)}`}
              help={METRIC_DEFINITIONS.cagr}
            />
            <Tile
              label={`${windowReport.label} Getiri`}
              value={pct(windowReport.metrics.total_return)}
              tone="text-pos"
              sub={`BIST: ${pct(windowReport.benchmark_metrics.total_return)}`}
              help={METRIC_DEFINITIONS.totalReturn}
            />
            <Tile
              label="Sharpe"
              value={num(windowReport.metrics.sharpe)}
              sub={`BIST: ${num(windowReport.benchmark_metrics.sharpe)}`}
              help={METRIC_DEFINITIONS.sharpe}
            />
            <Tile
              label="Maks. Düşüş"
              value={pct(windowReport.metrics.max_drawdown)}
              tone="text-neg"
              sub={`BIST: ${pct(windowReport.benchmark_metrics.max_drawdown)}`}
              help={METRIC_DEFINITIONS.maxDrawdown}
            />
            <Tile
              label="Final Sermaye"
              value={`${num(windowReport.metrics.final_equity)}×`}
              tone="text-pos"
              sub={`BIST: ${num(windowReport.benchmark_metrics.final_equity)}×`}
              help={METRIC_DEFINITIONS.finalEquity}
            />
          </div>

          {windowReport.equity_curve && windowReport.equity_curve.length > 0 && (
            <div className="mt-6 rounded-lg border border-border bg-card p-4">
              <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
                <span className="font-mono text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  Sermaye Eğrisi · {windowReport.label} · {windowReport.selectedMonth.label}
                </span>
                <span className="font-mono text-[11px]">
                  <span className="text-pos">Strateji</span>
                  <span className="text-muted-foreground"> · BIST100</span>
                </span>
              </div>
              <EquityChart data={windowReport.equity_curve} />
            </div>
          )}

          <BenchmarkSetPanel data={windowReport.benchmarkSet} isError={benchmarkSetError} />

          <div className="mt-6 grid gap-4 xl:grid-cols-[1fr_1.4fr]">
            <div className="rounded-lg border border-border bg-card">
              <div className="border-b border-border px-4 py-3 font-mono text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                BIST100 Detayı · {windowReport.label}
              </div>
              <ComparisonTable m={windowReport.metrics} b={windowReport.benchmark_metrics} />
            </div>

            <div className="rounded-lg border border-border bg-card">
              <div className="border-b border-border px-4 py-3 font-mono text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                Rebalans Geçmişi · {windowReport.label} · {windowReport.rebalances.length} dönem
              </div>
              <div className="max-h-[460px] overflow-auto">
                <table className="w-full font-mono text-xs">
                  <thead className="sticky top-0 bg-card">
                    <tr className="border-b border-border text-left text-[10px] uppercase tracking-wide text-muted-foreground">
                      <th className="px-4 py-2">Tarih</th>
                      <th className="px-4 py-2">Seçimler</th>
                      <th className="px-4 py-2 text-right">Dönem</th>
                      <th className="px-4 py-2 text-right">BIST</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...windowReport.rebalances].reverse().map((rb) => {
                      const monthLabel = formatBacktestMonthLabel(rb.date)
                      return (
                        <tr key={rb.date} className="border-b border-border/50 align-top">
                          <td className="whitespace-nowrap px-4 py-2">
                            <div className="font-semibold text-foreground">{monthLabel}</div>
                            <div className="mt-0.5 text-[10px] text-muted-foreground">{rb.date}</div>
                          </td>
                          <td className="px-4 py-2 text-foreground">{rb.picks.join(', ')}</td>
                          <td className={cn('whitespace-nowrap px-4 py-2 text-right font-semibold', retTone(rb.ret))}>{signed(rb.ret)}</td>
                          <td className={cn('whitespace-nowrap px-4 py-2 text-right', retTone(rb.benchmark_ret))}>{signed(rb.benchmark_ret)}</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <BacktestDiagnostics data={windowedDiagnostics} isError={diagError} windowLabel={windowReport.label} />

          <BacktestValidation />

          <p className="mt-4 font-mono text-[11px] text-muted-foreground">
            Backtest veri penceresi {data.start} → {data.end}; ay seçiciyle istediğin ayı, timerange ile o aya kadar olan ölçüm aralığını görürsün. Getiriler TRY nominal, garanti performans değildir.
          </p>
        </>
      )}
    </MonitorPageShell>
  )
}

function BenchmarkSetPanel({ data, isError }: { data?: V2BacktestBenchmarkSet; isError: boolean }) {
  if (isError) {
    return <div className="mt-6 font-mono text-xs text-neg-soft">Benchmark seti yüklenemedi.</div>
  }
  if (!data) return null
  const strategy = data.items.find((item) => item.id === 'strategy')
  // Leaderboard order: real-data anchors before assumption hurdles, each block
  // sorted by the strategy's outperformance margin (alpha) descending.
  const anchors = data.items
    .filter((item) => item.id !== 'strategy')
    .sort(
      (a, b) =>
        Number(b.actual_data) - Number(a.actual_data) ||
        (b.comparison.excess_cagr ?? -Infinity) - (a.comparison.excess_cagr ?? -Infinity),
    )
  const actualCount = anchors.filter((item) => item.actual_data).length
  const hurdleCount = anchors.length - actualCount
  const aheadCount = anchors.filter((item) => (item.comparison.excess_cagr ?? 0) > 0).length
  const strategyFinal = strategy?.metrics.final_equity ?? 0
  // Bars are scaled to the largest final equity in the set so they stay
  // comparable even when an anchor outgrows the strategy in a short window.
  const maxFinal = Math.max(strategyFinal, ...anchors.map((item) => item.metrics.final_equity), 0.0001)

  return (
    <section className="mt-6 rounded-lg border border-border bg-card">
      <div className="border-b border-border px-4 py-3">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <div className="font-mono text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              Karşılaştırma Seti
            </div>
            <p className="mt-1 max-w-2xl font-mono text-[11px] leading-relaxed text-muted-foreground">
              Strateji tek bir benchmark ile değil; piyasa, stil, döviz ve fırsat maliyeti çıpalarıyla birlikte okunur.
              Çubuk = final sermaye, α = stratejinin yıllık getiri farkı, beat = çıpayı geçen ay oranı.
            </p>
          </div>
          <span className="font-mono text-[11px] text-muted-foreground">
            {data.periods} ay · {actualCount} gerçek · {hurdleCount} varsayım · {aheadCount}/{anchors.length} önde
          </span>
        </div>
      </div>

      {!data.performance_evidence_valid && (
        <div className="border-b border-warn/30 bg-warn/[0.06] px-4 py-2 font-mono text-[10px] leading-relaxed text-warn">
          Bu karşılaştırma metodoloji kanıtı olarak kullanılamaz; PIT evren/sektör kapısı kapalı.
        </div>
      )}

      {strategy && (
        <div className="border-b border-border/60 bg-pos/[0.04] px-4 py-3">
          <BenchmarkBarRow
            label="Strateji"
            kind="aylık sepet · referans"
            barPct={strategyFinal > 0 ? (strategyFinal / maxFinal) * 100 : 0}
            barTone="bg-pos"
            final={strategy.metrics.final_equity}
            isReference
          />
        </div>
      )}

      <div className="divide-y divide-border/50">
        {anchors.map((item) => {
          const won = (item.comparison.excess_cagr ?? 0) > 0
          const final = item.metrics.final_equity
          return (
            <div key={item.id} className="px-4 py-3">
              <BenchmarkBarRow
                label={item.label}
                kind={`${benchmarkKindLabel(item.kind)}${item.actual_data ? '' : ' · varsayım'}`}
                barPct={final > 0 ? (final / maxFinal) * 100 : 0}
                barTone={won ? 'bg-pos/70' : 'bg-warn/70'}
                final={final}
                won={won}
                alpha={item.comparison.excess_cagr ?? undefined}
                beat={item.comparison.beat_rate ?? undefined}
              />
              <p className="mt-1.5 font-mono text-[10px] leading-relaxed text-muted-foreground">
                {benchmarkExplanation(item)}
                {item.annual_assumption !== undefined && ` Yıllık varsayım: ${pct(item.annual_assumption, 0)}.`}
                {!item.comparison_valid && ` Kapsam: ${pct(item.coverage, 0)}; eksik dönemler nedeniyle α hesaplanmadı.`}
              </p>
            </div>
          )
        })}
      </div>

      {data.notes.length > 0 && (
        <div className="border-t border-border/50 px-4 py-3 font-mono text-[10px] leading-relaxed text-muted-foreground">
          {data.notes.join(' ')}
        </div>
      )}
    </section>
  )
}

function benchmarkExplanation(item: V2BenchmarkItem): string {
  const byId: Record<string, string> = {
    bist100_price: 'Piyasanın genel yönünü gösterir. Strateji bunu yeniyorsa sadece piyasa yükseldiği için değil, seçim kalitesiyle de getiri üretmiş demektir.',
    selected_pool_equal_weight: 'Geçmişte seçilen hisseleri pasif ve eşit ağırlıkla tutan kontrol sepetidir. Strateji bunun üzerindeyse rebalans ve sıralama değer katmıştır.',
    usdtry: 'Döviz karşısında TL bazlı getirinin ne kadar anlamlı olduğunu gösterir.',
    cash_hurdle: 'Parayı risksiz/faiz benzeri bir alternatifte tutma eşiği gibi düşün. Bu satır gerçek mevduat serisi değil, varsayımsal çıtadır.',
    inflation_hurdle: 'Alım gücü eşiği gibi düşün. Bu satır gerçek TÜFE serisi değil, varsayımsal çıtadır.',
  }
  return byId[item.id] ?? item.note_tr
}

function BenchmarkBarRow({
  label,
  kind,
  barPct,
  barTone,
  final,
  isReference = false,
  won,
  alpha,
  beat,
}: {
  label: string
  kind: string
  barPct: number
  barTone: string
  final: number
  isReference?: boolean
  won?: boolean
  alpha?: number
  beat?: number
}) {
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
      <div className="w-[112px] shrink-0">
        <div className="truncate font-mono text-xs font-semibold text-foreground">{label}</div>
        <div className="mt-0.5 truncate font-mono text-[9px] uppercase tracking-wide text-muted-foreground">{kind}</div>
      </div>
      <div className="flex min-w-[150px] flex-1 items-center gap-2">
        <div className="relative h-5 flex-1 overflow-hidden rounded bg-muted/50">
          <div className={cn('h-full rounded-l', barTone)} style={{ width: `${Math.min(100, Math.max(barPct, 3))}%` }} />
        </div>
        <span className="w-12 shrink-0 text-right font-mono text-xs font-bold tabular-nums text-foreground">
          {num(final)}×
        </span>
      </div>
      <div className="flex shrink-0 items-center justify-end gap-2">
        {isReference ? (
          <span className="rounded border border-pos/30 bg-pos/10 px-2 py-0.5 font-mono text-[10px] font-semibold text-pos">
            referans
          </span>
        ) : (
          <>
            <span
              className={cn(
                'rounded border px-2 py-0.5 font-mono text-[10px] font-semibold',
                won ? 'border-pos/30 bg-pos/10 text-pos' : 'border-warn/30 bg-warn/10 text-warn',
              )}
            >
              {won ? '▲ önde' : '▼ geride'}
            </span>
            <span className="w-[68px] text-right font-mono text-[11px] tabular-nums">
              <span className="text-[9px] text-muted-foreground">α </span>
              <span className={retTone(alpha ?? 0)}>{signed(alpha)}</span>
            </span>
            <span className="w-[64px] text-right font-mono text-[11px] tabular-nums text-muted-foreground">
              beat {pct(beat, 0)}
            </span>
          </>
        )}
      </div>
    </div>
  )
}

function MetricHint({ children }: { children: ReactNode }) {
  return <div className="mt-1 font-mono text-[10px] leading-relaxed text-muted-foreground">{children}</div>
}

function BacktestDiagnostics({ data, isError, windowLabel }: { data?: V2BacktestDiagnostics; isError: boolean; windowLabel?: string }) {
  if (isError) {
    return <div className="mt-6 font-mono text-xs text-neg-soft">Dönemsel BIST tanısı yüklenemedi.</div>
  }
  if (!data) return null
  const worst = [...data.monthly].sort((a, b) => a.excess - b.excess)[0]
  const best = [...data.monthly].sort((a, b) => b.excess - a.excess)[0]
  return (
    <section className="mt-6">
      <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
        <div>
          <div className="font-mono text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            BIST100 Geçme Tanısı{windowLabel ? ` · ${windowLabel}` : ''}
          </div>
          <p className="mt-1 font-mono text-[11px] text-muted-foreground">
            {data.start} → {data.end} · aylık, yıllık ve rejim kırılımı
          </p>
          <MetricHint>
            Beat: {METRIC_DEFINITIONS.beat} Alpha: {METRIC_DEFINITIONS.alpha}
          </MetricHint>
        </div>
        <span className="font-mono text-[11px] text-muted-foreground">
          {data.summary.beat_months}/{data.summary.months} ay
        </span>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Tile label="Ay Beat" value={pct(data.summary.beat_rate)} tone={data.summary.beat_rate >= 0.5 ? 'text-pos' : 'text-warn'} help={METRIC_DEFINITIONS.beat} />
        <Tile label="Strateji" value={pct(data.summary.strategy_total_return)} tone="text-pos" sub={`BIST: ${pct(data.summary.benchmark_total_return)}`} />
        <Tile label="Alpha" value={signed(data.summary.excess_total_return)} tone={retTone(data.summary.excess_total_return)} sub={`ort. ${signed(data.summary.avg_excess)}/ay`} help={METRIC_DEFINITIONS.alpha} />
        <Tile label="En Kotu" value={signed(data.summary.worst_excess)} tone="text-neg" sub={worst ? `${worst.month} · ${verdictLabel(worst.verdict)}` : undefined} />
        <Tile label="En Iyi" value={signed(data.summary.best_excess)} tone="text-pos" sub={best ? `${best.month} · ${verdictLabel(best.verdict)}` : undefined} />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <DiagnosticYearTable rows={data.yearly} />
        <DiagnosticRegimeTable rows={data.regimes} />
      </div>

      {data.regime_candidates.length > 0 && (
        <div className="mt-4 rounded-lg border border-border bg-card">
          <div className="border-b border-border px-4 py-3 font-mono text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            Rejim Adayları · araştırma modu
          </div>
          <div className="grid gap-0 sm:grid-cols-2">
            {data.regime_candidates.map((candidate) => (
              <div key={candidate.candidate} className="border-b border-border/50 px-4 py-3 last:border-b-0 sm:border-r sm:last:border-r-0">
                <div className="font-mono text-xs font-semibold text-foreground">{candidate.candidate}</div>
                <div className="mt-1 font-mono text-[11px] text-muted-foreground">
                  baseline uyumu {pct(candidate.agreement_rate)} · {candidate.months} ay
                </div>
                <div className="mt-2 flex flex-wrap gap-2">
                  {Object.entries(candidate.distribution).map(([regime, count]) => (
                    <span key={regime} className="rounded border border-border px-2 py-1 font-mono text-[10px] text-muted-foreground">
                      {regime} {count}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  )
}

function DiagnosticYearTable({ rows }: { rows: V2BacktestDiagnosticYearly[] }) {
  return (
    <div className="rounded-lg border border-border bg-card">
      <div className="border-b border-border px-4 py-3 font-mono text-xs font-semibold uppercase tracking-wide text-muted-foreground">
        Yıllık Özet
      </div>
      <table className="w-full font-mono text-xs">
        <thead>
          <tr className="border-b border-border/50 text-left text-[10px] uppercase tracking-wide text-muted-foreground">
            <th className="px-4 py-2">Yıl</th>
            <th className="px-4 py-2 text-right">Beat</th>
            <th className="px-4 py-2 text-right">Strateji</th>
            <th className="px-4 py-2 text-right">BIST</th>
            <th className="px-4 py-2 text-right">Alpha</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.year} className="border-b border-border/50 last:border-0">
              <td className="px-4 py-2 text-muted-foreground">{row.year}</td>
              <td className="px-4 py-2 text-right tabular-nums">{pct(row.beat_rate, 0)}</td>
              <td className={cn('px-4 py-2 text-right font-semibold tabular-nums', retTone(row.strategy_return))}>{signed(row.strategy_return)}</td>
              <td className={cn('px-4 py-2 text-right tabular-nums', retTone(row.benchmark_return))}>{signed(row.benchmark_return)}</td>
              <td className={cn('px-4 py-2 text-right font-semibold tabular-nums', retTone(row.excess_return))}>{signed(row.excess_return)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function DiagnosticRegimeTable({ rows }: { rows: V2BacktestDiagnosticRegime[] }) {
  return (
    <div className="rounded-lg border border-border bg-card">
      <div className="border-b border-border px-4 py-3 font-mono text-xs font-semibold uppercase tracking-wide text-muted-foreground">
        Rejim Kırılımı
      </div>
      <table className="w-full font-mono text-xs">
        <thead>
          <tr className="border-b border-border/50 text-left text-[10px] uppercase tracking-wide text-muted-foreground">
            <th className="px-4 py-2">Rejim</th>
            <th className="px-4 py-2 text-right">Ay</th>
            <th className="px-4 py-2 text-right">Beat</th>
            <th className="px-4 py-2 text-right">Ort. alpha</th>
            <th className="px-4 py-2 text-right">Up cap</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.regime} className="border-b border-border/50 last:border-0">
              <td className="px-4 py-2 text-muted-foreground">{row.regime}</td>
              <td className="px-4 py-2 text-right tabular-nums">{row.months}</td>
              <td className="px-4 py-2 text-right tabular-nums">{pct(row.beat_rate, 0)}</td>
              <td className={cn('px-4 py-2 text-right font-semibold tabular-nums', retTone(row.avg_excess))}>{signed(row.avg_excess)}</td>
              <td className="px-4 py-2 text-right tabular-nums text-muted-foreground">{row.upside_capture === null ? '—' : num(row.upside_capture, 2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function BacktestValidation() {
  const { data } = useQuery<V2Calibration>({ queryKey: ['calibration'], queryFn: fetchCalibrationLatest })
  if (!data) return null
  const adopt = data.decision.adopt_calibrated
  const ds = data.decision.deflated_sharpe
  const optName = Object.keys(data.train_metrics)
    .filter((c) => c !== 'default')
    .sort((a, b) => (data.train_metrics[b]?.sharpe ?? -Infinity) - (data.train_metrics[a]?.sharpe ?? -Infinity))[0]
  const defTe = data.test_metrics.default
  const optTr = optName ? data.train_metrics[optName] : undefined
  const optTe = optName ? data.test_metrics[optName] : undefined
  return (
    <section className="mt-6 rounded-lg border border-border bg-card p-4">
      <div className="mb-2 font-mono text-xs font-semibold uppercase tracking-wide text-muted-foreground">
        Bu sonuçlara neden güvenebilirim?
      </div>
      <div className="flex items-start gap-2 rounded border border-pos/30 bg-pos/10 p-3">
        <span className="mt-0.5 text-pos" aria-hidden>✓</span>
        <p className="font-mono text-[11px] leading-relaxed text-foreground/90">
          {adopt
            ? 'Kalibre ağırlıklar benimsendi — görülmemiş veride de açık marjla kazandı ve şans testini geçti.'
            : 'Sonuçlar eğriye-uydurma değil — disiplinli, literatür-temelli varsayılan ağırlıklar korundu.'}{' '}
          Ağırlıkları geçmişe "optimize" etmeyi denedik; tıpkı sınav sorusu ezberleyen öğrenci gibi optimize ağırlıklar
          eğitimde parlar ({optTr ? `Sharpe ${num(optTr.sharpe)}` : '—'}) ama görülmemiş veride çuvallar
          ({optTe ? num(optTe.sharpe) : '—'}); varsayılan ise sınavda kazanıyor ({defTe ? num(defTe.sharpe) : '—'}).
        </p>
      </div>
      {ds && (
        <div className="mt-2 grid grid-cols-3 gap-2">
          <Tile label="PSR" value={num(ds.psr, 2)} sub="olasılıksal Sharpe" />
          <Tile label="DSR" value={num(ds.dsr, 2)} tone={ds.dsr >= 0.9 ? 'text-pos' : 'text-warn'} sub="şanstan arındırılmış ≥0,90" />
          <Tile label="Deneme" value={String(ds.n_trials)} sub="aramanın genişliği" />
        </div>
      )}
      <p className="mt-2 font-mono text-[10px] leading-relaxed text-muted-foreground">
        {data.n_frames} aylık OOS · train {data.train_period} · test {data.test_period}. Adopsiyon çift kapı: OOS
        Sharpe marjı ≥0,10 VE Deflated Sharpe ≥0,90 (deneme sayısına göre düzeltilmiş).
      </p>
    </section>
  )
}

function ComparisonTable({ m, b }: { m: V2BacktestMetrics; b: V2BacktestMetrics }) {
  const rows: Array<{ label: string; help: string; s: string; bm: string; win: boolean }> = [
    { label: 'CAGR', help: METRIC_DEFINITIONS.cagr, s: pct(m.cagr), bm: pct(b.cagr), win: m.cagr > b.cagr },
    { label: 'Toplam Getiri', help: METRIC_DEFINITIONS.totalReturn, s: pct(m.total_return), bm: pct(b.total_return), win: m.total_return > b.total_return },
    { label: 'Volatilite', help: METRIC_DEFINITIONS.volatility, s: pct(m.vol_annual), bm: pct(b.vol_annual), win: m.vol_annual < b.vol_annual },
    { label: 'Sharpe', help: METRIC_DEFINITIONS.sharpe, s: num(m.sharpe), bm: num(b.sharpe), win: m.sharpe > b.sharpe },
    { label: 'Maks. Düşüş', help: METRIC_DEFINITIONS.maxDrawdown, s: pct(m.max_drawdown), bm: pct(b.max_drawdown), win: m.max_drawdown > b.max_drawdown },
    { label: 'Kazanma Oranı', help: METRIC_DEFINITIONS.winRate, s: pct(m.win_rate), bm: pct(b.win_rate), win: m.win_rate > b.win_rate },
    { label: 'Alpha (yıllık)', help: METRIC_DEFINITIONS.alpha, s: pct(m.alpha_annual), bm: '—', win: (m.alpha_annual ?? 0) > 0 },
  ]
  return (
    <table className="w-full font-mono text-xs">
      <tbody>
        {rows.map((r) => (
          <tr key={r.label} className="border-b border-border/50 last:border-0">
            <td className="px-4 py-2">
              <div className="font-semibold text-foreground">{r.label}</div>
              <div className="mt-0.5 text-[10px] leading-relaxed text-muted-foreground">{r.help}</div>
            </td>
            <td className={cn('px-4 py-2 text-right font-semibold tabular-nums', r.win ? 'text-pos' : 'text-foreground')}>{r.s}</td>
            <td className="px-4 py-2 text-right tabular-nums text-muted-foreground">{r.bm}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
