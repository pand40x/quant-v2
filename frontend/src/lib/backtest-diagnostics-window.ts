import type {
  Regime,
  V2BacktestDiagnostics,
  V2BacktestDiagnosticMonthly,
  V2BacktestDiagnosticRegime,
  V2BacktestDiagnosticsSummary,
  V2BacktestDiagnosticYearly,
  V2BacktestRegimeCandidate,
} from './api'

// Re-derive the "BIST100 Geçme Tanısı" panel for a selected timerange. The
// diagnostics `monthly` array is 1:1 (same order/length) with the backtest
// `rebalances`, so the window's slice bounds index it directly. These helpers
// mirror the backend pure aggregations in `backtest/diagnostics.py`
// (`_summarize_period`, `_yearly_summary`, `_regime_summary`,
// `_candidate_report_from_labels`) — same 4-digit rounding — so the full-period
// view stays identical to the server payload.

function round4(value: number): number {
  return Math.round((value + Number.EPSILON) * 1e4) / 1e4
}

function compound(returns: number[]): number {
  return round4(returns.reduce((equity, ret) => equity * (1 + ret), 1) - 1)
}

function regimeKey(regime: Regime | undefined): Regime {
  return regime ?? 'UNKNOWN'
}

function countBy<T extends string>(values: T[]): Record<string, number> {
  const out: Record<string, number> = {}
  for (const key of [...new Set(values)].sort()) {
    out[key] = values.filter((value) => value === key).length
  }
  return out
}

function summarize(rows: V2BacktestDiagnosticMonthly[]): V2BacktestDiagnosticsSummary {
  const months = rows.length
  const beat = rows.filter((row) => row.beat_benchmark).length
  const strat = compound(rows.map((row) => row.strategy_ret))
  const bench = compound(rows.map((row) => row.benchmark_ret))
  const excesses = rows.map((row) => row.excess)
  return {
    months,
    beat_months: beat,
    beat_rate: months ? round4(beat / months) : 0,
    strategy_total_return: strat,
    benchmark_total_return: bench,
    excess_total_return: round4(strat - bench),
    avg_excess: months ? round4(excesses.reduce((sum, value) => sum + value, 0) / months) : 0,
    worst_excess: excesses.length ? round4(Math.min(...excesses)) : 0,
    best_excess: excesses.length ? round4(Math.max(...excesses)) : 0,
    verdicts: countBy(rows.map((row) => row.verdict)),
  }
}

function groupBy<K>(rows: V2BacktestDiagnosticMonthly[], key: (row: V2BacktestDiagnosticMonthly) => K): Map<K, V2BacktestDiagnosticMonthly[]> {
  const map = new Map<K, V2BacktestDiagnosticMonthly[]>()
  for (const row of rows) {
    const bucket = map.get(key(row))
    if (bucket) bucket.push(row)
    else map.set(key(row), [row])
  }
  return map
}

function yearlySummary(rows: V2BacktestDiagnosticMonthly[]): V2BacktestDiagnosticYearly[] {
  const grouped = groupBy(rows, (row) => row.year)
  return [...grouped.keys()]
    .sort((a, b) => a - b)
    .map((year) => {
      const items = grouped.get(year)!
      const strat = compound(items.map((row) => row.strategy_ret))
      const bench = compound(items.map((row) => row.benchmark_ret))
      const beat = items.filter((row) => row.beat_benchmark).length
      return {
        year,
        months: items.length,
        beat_months: beat,
        beat_rate: round4(beat / items.length),
        strategy_return: strat,
        benchmark_return: bench,
        excess_return: round4(strat - bench),
        avg_excess: round4(items.reduce((sum, row) => sum + row.excess, 0) / items.length),
      }
    })
}

function capture(items: V2BacktestDiagnosticMonthly[], positiveBenchmark: boolean): number | null {
  const subset = items.filter((row) => (positiveBenchmark ? row.benchmark_ret > 0 : row.benchmark_ret < 0))
  if (!subset.length) return null
  const avgBench = subset.reduce((sum, row) => sum + row.benchmark_ret, 0) / subset.length
  if (avgBench === 0) return null
  const avgStrat = subset.reduce((sum, row) => sum + row.strategy_ret, 0) / subset.length
  return round4(avgStrat / avgBench)
}

function regimeSummary(rows: V2BacktestDiagnosticMonthly[]): V2BacktestDiagnosticRegime[] {
  const grouped = groupBy(rows, (row) => regimeKey(row.regime))
  return [...grouped.keys()]
    .sort()
    .map((regime) => {
      const items = grouped.get(regime)!
      const strat = compound(items.map((row) => row.strategy_ret))
      const bench = compound(items.map((row) => row.benchmark_ret))
      const beat = items.filter((row) => row.beat_benchmark).length
      return {
        regime,
        months: items.length,
        beat_months: beat,
        beat_rate: round4(beat / items.length),
        strategy_return: strat,
        benchmark_return: bench,
        excess_return: round4(strat - bench),
        avg_excess: round4(items.reduce((sum, row) => sum + row.excess, 0) / items.length),
        upside_capture: capture(items, true),
        downside_capture: capture(items, false),
      }
    })
}

function candidateSummary(rows: V2BacktestDiagnosticMonthly[]): V2BacktestRegimeCandidate[] {
  const keys: string[] = []
  for (const row of rows) {
    for (const key of Object.keys(row.candidate_regimes ?? {})) {
      if (!keys.includes(key)) keys.push(key)
    }
  }
  return keys.map((candidate) => {
    const labels = rows
      .map((row) => row.candidate_regimes?.[candidate])
      .filter((label): label is string => label !== undefined)
    let usable = 0
    let agreements = 0
    for (const row of rows) {
      const label = row.candidate_regimes?.[candidate]
      if (label === undefined) continue
      const baseline = regimeKey(row.regime)
      if (baseline !== 'UNKNOWN') {
        usable += 1
        if (label === baseline) agreements += 1
      }
    }
    return {
      candidate,
      months: labels.length,
      agreement_rate: usable ? round4(agreements / usable) : 0,
      distribution: countBy(labels),
    }
  })
}

/**
 * Re-derive diagnostics for an inclusive `[startIndex, endIndex]` slice of the
 * rebalance history. Returns the original payload untouched when the slice is
 * the full period (keeps the run's configured start/end and guarantees the
 * "Tüm" view matches the server).
 */
export function buildWindowedDiagnostics(
  diagnostics: V2BacktestDiagnostics,
  startIndex: number,
  endIndex: number,
): V2BacktestDiagnostics {
  const total = diagnostics.monthly.length
  if (total === 0) return diagnostics
  const start = Math.max(0, startIndex)
  const end = Math.min(endIndex, total - 1)
  if (start <= 0 && end >= total - 1) return diagnostics

  const monthly = diagnostics.monthly.slice(start, end + 1)
  return {
    strategy_id: diagnostics.strategy_id,
    start: monthly.length ? monthly[0].date : diagnostics.start,
    end: monthly.length ? monthly[monthly.length - 1].date : diagnostics.end,
    summary: summarize(monthly),
    monthly,
    yearly: yearlySummary(monthly),
    regimes: regimeSummary(monthly),
    regime_candidates: candidateSummary(monthly),
  }
}
