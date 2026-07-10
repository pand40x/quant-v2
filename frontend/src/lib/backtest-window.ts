import type {
  V2BacktestBenchmarkSet,
  V2BacktestLatest,
  V2BacktestMetrics,
  V2BenchmarkItem,
} from './api'

export type BacktestWindowKey = '1m' | '3m' | '6m' | '1y' | 'all'

export const BACKTEST_WINDOW_OPTIONS: Array<{ key: BacktestWindowKey; label: string; months: number | null }> = [
  { key: '1m', label: '1A', months: 1 },
  { key: '3m', label: '3A', months: 3 },
  { key: '6m', label: '6A', months: 6 },
  { key: '1y', label: '1Y', months: 12 },
  { key: 'all', label: 'Tüm', months: null },
]

const MONTHS_TR = [
  'Ocak',
  'Şubat',
  'Mart',
  'Nisan',
  'Mayıs',
  'Haziran',
  'Temmuz',
  'Ağustos',
  'Eylül',
  'Ekim',
  'Kasım',
  'Aralık',
]

const MONTHS_TR_SHORT = ['Oca', 'Şub', 'Mar', 'Nis', 'May', 'Haz', 'Tem', 'Ağu', 'Eyl', 'Eki', 'Kas', 'Ara']

export interface BacktestMonthOption {
  index: number
  date: string
  label: string
  shortLabel: string
  yearMonth: string
}

export interface BacktestWindowReport {
  key: BacktestWindowKey
  label: string
  periods: number
  years: number
  selectedMonth: BacktestMonthOption
  startMonth: BacktestMonthOption
  /** Inclusive slice bounds into `data.rebalances` (and the 1:1 diagnostics
   * monthly array) so downstream panels can window themselves identically. */
  startIndex: number
  endIndex: number
  metrics: V2BacktestMetrics
  benchmark_metrics: V2BacktestMetrics
  rebalances: V2BacktestLatest['rebalances']
  equity_curve: V2BacktestLatest['equity_curve']
  benchmarkSet?: V2BacktestBenchmarkSet
}

function optionFor(key: BacktestWindowKey) {
  return (
    BACKTEST_WINDOW_OPTIONS.find((option) => option.key === key) ??
    BACKTEST_WINDOW_OPTIONS.find((option) => option.key === '1y') ??
    BACKTEST_WINDOW_OPTIONS[0]
  )
}

function clampEndIndex(total: number, endIndex?: number): number {
  if (total <= 0) return 0
  if (endIndex === undefined || !Number.isFinite(endIndex)) return total - 1
  return Math.max(0, Math.min(total - 1, Math.floor(endIndex)))
}

function sliceStart(endIndex: number, key: BacktestWindowKey): number {
  const option = optionFor(key)
  if (option.months === null) return 0
  return Math.max(0, endIndex + 1 - option.months)
}

function round(value: number, digits: number): number {
  const factor = 10 ** digits
  return Math.round((value + Number.EPSILON) * factor) / factor
}

function compact(returns: Array<number | null | undefined>): number[] {
  return returns.filter((value): value is number => typeof value === 'number' && Number.isFinite(value))
}

function yearsFor(key: BacktestWindowKey, periods: number, fullYears: number): number {
  if (key === 'all' && fullYears > 0) return fullYears
  return Math.max(periods / 12, 1 / 12)
}

export function formatBacktestMonthLabel(date: string): string {
  const parsed = new Date(`${date.slice(0, 10)}T00:00:00`)
  if (Number.isNaN(parsed.getTime())) return date
  return `${MONTHS_TR[parsed.getMonth()]} ${parsed.getFullYear()}`
}

function formatShortMonthLabel(date: string): string {
  const parsed = new Date(`${date.slice(0, 10)}T00:00:00`)
  if (Number.isNaN(parsed.getTime())) return date
  return `${MONTHS_TR_SHORT[parsed.getMonth()]} ${parsed.getFullYear()}`
}

function monthOption(row: V2BacktestLatest['rebalances'][number], index: number): BacktestMonthOption {
  return {
    index,
    date: row.date,
    label: formatBacktestMonthLabel(row.date),
    shortLabel: formatShortMonthLabel(row.date),
    yearMonth: row.date.slice(0, 7),
  }
}

export function buildBacktestMonthOptions(data: V2BacktestLatest): BacktestMonthOption[] {
  return data.rebalances.map((row, index) => monthOption(row, index))
}

export function metricsFromMonthlyReturns(
  returns: Array<number | null | undefined>,
  years: number,
): V2BacktestMetrics {
  const arr = compact(returns)
  const n = arr.length
  const finalEquity = arr.reduce((equity, ret) => equity * (1 + ret), 1)
  const totalReturn = finalEquity - 1
  const cagr = finalEquity > 0 && years > 0 ? finalEquity ** (1 / years) - 1 : -1
  const mean = n > 0 ? arr.reduce((sum, ret) => sum + ret, 0) / n : 0
  const variance = n > 1
    ? arr.reduce((sum, ret) => sum + (ret - mean) ** 2, 0) / (n - 1)
    : 0
  const std = Math.sqrt(variance)
  const curve = arr.reduce<number[]>((points, ret) => {
    points.push(points[points.length - 1] * (1 + ret))
    return points
  }, [1])
  let high = 1
  let maxDrawdown = 0
  for (const point of curve.slice(1)) {
    high = Math.max(high, point)
    maxDrawdown = Math.min(maxDrawdown, point / high - 1)
  }

  return {
    total_return: round(totalReturn, 4),
    cagr: round(cagr, 4),
    vol_annual: round(std * Math.sqrt(12), 4),
    sharpe: std > 0 ? round((mean / std) * Math.sqrt(12), 3) : 0,
    max_drawdown: round(maxDrawdown, 4),
    win_rate: n > 0 ? round(arr.filter((ret) => ret > 0).length / n, 3) : 0,
    final_equity: round(finalEquity, 4),
  }
}

function buildEquityCurve(
  rows: V2BacktestLatest['rebalances'],
  sourceCurve: V2BacktestLatest['equity_curve'],
  fallbackEnd: string,
): V2BacktestLatest['equity_curve'] {
  if (rows.length === 0) return []

  const first = rows[0]
  const last = rows[rows.length - 1]
  const firstExit = first.exit_date
  const windowEnd = last.exit_date ?? fallbackEnd
  const firstExitPoint = firstExit
    ? sourceCurve.find((point) => point.date === firstExit)
    : undefined
  if (first.enter_date && firstExitPoint) {
    const strategyStart = firstExitPoint.strategy / (1 + first.ret)
    const benchmarkStart = firstExitPoint.benchmark / (1 + first.benchmark_ret)
    if (strategyStart > 0 && benchmarkStart > 0) {
      const daily = sourceCurve.filter(
        (point) => point.date >= first.enter_date! && point.date <= windowEnd,
      )
      return [
        { date: first.date, strategy: 1, benchmark: 1 },
        ...daily.map((point) => ({
          date: point.date,
          strategy: round(point.strategy / strategyStart, 4),
          benchmark: round(point.benchmark / benchmarkStart, 4),
        })),
      ]
    }
  }

  // Compatibility fallback for synthetic/legacy monthly curves.
  let strategy = 1
  let benchmark = 1
  const curve: V2BacktestLatest['equity_curve'] = [{
    date: rows[0].date,
    strategy,
    benchmark,
  }]
  rows.forEach((row, i) => {
    strategy *= 1 + row.ret
    benchmark *= 1 + row.benchmark_ret
    const date = row.exit_date ?? rows[i + 1]?.date ?? fallbackEnd
    curve.push({
      date,
      strategy: round(strategy, 4),
      benchmark: round(benchmark, 4),
    })
  })
  return curve
}

function maxDrawdownFromCurve(
  curve: V2BacktestLatest['equity_curve'],
  key: 'strategy' | 'benchmark',
): number {
  let peak = 1
  let maxDrawdown = 0
  for (const point of curve) {
    const value = point[key]
    peak = Math.max(peak, value)
    maxDrawdown = Math.min(maxDrawdown, value / peak - 1)
  }
  return round(maxDrawdown, 4)
}

function compareToStrategy(
  strategyMetrics: V2BacktestMetrics,
  strategyReturns: number[],
  returns: Array<number | null>,
  metrics: V2BacktestMetrics,
): V2BenchmarkItem['comparison'] {
  const pairs = strategyReturns
    .map((strategyRet, i) => ({ strategyRet, benchmarkRet: returns[i] }))
    .filter((pair): pair is { strategyRet: number; benchmarkRet: number } => pair.benchmarkRet !== null)
  const beatMonths = pairs.filter((pair) => pair.strategyRet > pair.benchmarkRet).length
  return {
    beat_months: beatMonths,
    beat_rate: pairs.length > 0 ? round(beatMonths / pairs.length, 4) : null,
    excess_total_return: round(strategyMetrics.total_return - metrics.total_return, 4),
    excess_cagr: round(strategyMetrics.cagr - metrics.cagr, 4),
  }
}

function windowBenchmarkSet(
  benchmarkSet: V2BacktestBenchmarkSet,
  key: BacktestWindowKey,
  start: number,
  count: number,
  years: number,
  strategyReturns: number[],
  strategyMetrics: V2BacktestMetrics,
): V2BacktestBenchmarkSet {
  if (key === 'all') return benchmarkSet
  const items = benchmarkSet.items.map((item) => {
    const monthly_returns = item.monthly_returns.slice(start, start + count)
    const metrics = metricsFromMonthlyReturns(monthly_returns, years)
    return {
      ...item,
      metrics,
      monthly_returns,
      comparison: item.id === 'strategy'
        ? {
            beat_months: null,
            beat_rate: null,
            excess_total_return: null,
            excess_cagr: null,
          }
        : compareToStrategy(strategyMetrics, strategyReturns, monthly_returns, metrics),
    }
  })
  return {
    ...benchmarkSet,
    years: round(years, 2),
    periods: count,
    items,
    monthly: benchmarkSet.monthly.slice(start, start + count),
  }
}

export function buildBacktestWindowReport(
  data: V2BacktestLatest,
  benchmarkSet: V2BacktestBenchmarkSet | undefined,
  key: BacktestWindowKey = '1y',
  endIndex?: number,
): BacktestWindowReport {
  const option = optionFor(key)
  const selectedEnd = clampEndIndex(data.rebalances.length, endIndex)
  const start = sliceStart(selectedEnd, key)
  const rebalances = data.rebalances.slice(start, selectedEnd + 1)
  const years = yearsFor(key, rebalances.length, data.years)
  const monthOptions = buildBacktestMonthOptions(data)
  const selectedMonth = monthOptions[selectedEnd] ?? {
    index: 0,
    date: data.end,
    label: formatBacktestMonthLabel(data.end),
    shortLabel: formatShortMonthLabel(data.end),
    yearMonth: data.end.slice(0, 7),
  }
  const startMonth = monthOptions[start] ?? selectedMonth

  if (key === 'all') {
    const allRows = data.rebalances.slice(0, selectedEnd + 1)
    if (selectedEnd === data.rebalances.length - 1) {
      return {
        key,
        label: option.label,
        periods: data.rebalances.length,
        years,
        selectedMonth,
        startMonth: monthOptions[0] ?? selectedMonth,
        startIndex: 0,
        endIndex: selectedEnd,
        metrics: data.metrics,
        benchmark_metrics: data.benchmark_metrics,
        rebalances: data.rebalances,
        equity_curve: data.equity_curve,
        benchmarkSet,
      }
    }
    const partialYears = yearsFor('1y', allRows.length, data.years)
    const strategyReturns = allRows.map((row) => row.ret)
    const benchmarkReturns = allRows.map((row) => row.benchmark_ret)
    const metrics = metricsFromMonthlyReturns(strategyReturns, partialYears)
    const benchmarkMetrics = metricsFromMonthlyReturns(benchmarkReturns, partialYears)
    const equityCurve = buildEquityCurve(allRows, data.equity_curve, selectedMonth.date)
    metrics.max_drawdown = maxDrawdownFromCurve(equityCurve, 'strategy')
    benchmarkMetrics.max_drawdown = maxDrawdownFromCurve(equityCurve, 'benchmark')
    return {
      key,
      label: option.label,
      periods: allRows.length,
      years: partialYears,
      selectedMonth,
      startMonth: monthOptions[0] ?? selectedMonth,
      startIndex: 0,
      endIndex: selectedEnd,
      metrics,
      benchmark_metrics: benchmarkMetrics,
      rebalances: allRows,
      equity_curve: equityCurve,
      benchmarkSet: benchmarkSet
        ? windowBenchmarkSet(benchmarkSet, '1y', 0, allRows.length, partialYears, strategyReturns, metrics)
        : undefined,
    }
  }

  const strategyReturns = rebalances.map((row) => row.ret)
  const benchmarkReturns = rebalances.map((row) => row.benchmark_ret)
  const metrics = metricsFromMonthlyReturns(strategyReturns, years)
  const benchmarkMetrics = metricsFromMonthlyReturns(benchmarkReturns, years)
  const equityCurve = buildEquityCurve(rebalances, data.equity_curve, data.end)
  metrics.max_drawdown = maxDrawdownFromCurve(equityCurve, 'strategy')
  benchmarkMetrics.max_drawdown = maxDrawdownFromCurve(equityCurve, 'benchmark')

  return {
    key,
    label: option.label,
    periods: rebalances.length,
    years,
    selectedMonth,
    startMonth,
    startIndex: start,
    endIndex: selectedEnd,
    metrics,
    benchmark_metrics: benchmarkMetrics,
    rebalances,
    equity_curve: equityCurve,
    benchmarkSet: benchmarkSet
      ? windowBenchmarkSet(benchmarkSet, key, start, rebalances.length, years, strategyReturns, metrics)
      : undefined,
  }
}
