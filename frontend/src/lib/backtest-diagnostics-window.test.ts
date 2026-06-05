import { describe, expect, it } from 'vitest'

import { buildWindowedDiagnostics } from './backtest-diagnostics-window'
import type { Regime, V2BacktestDiagnostics, V2BacktestDiagnosticMonthly } from './api'

function month(
  date: string,
  strategy_ret: number,
  benchmark_ret: number,
  regime: Regime,
  candidates: Record<string, string>,
): V2BacktestDiagnosticMonthly {
  const excess = Math.round((strategy_ret - benchmark_ret) * 1e4) / 1e4
  return {
    date,
    month: date.slice(0, 7),
    year: Number(date.slice(0, 4)),
    strategy_ret,
    benchmark_ret,
    excess,
    beat_benchmark: excess > 0,
    verdict: excess > 0 ? 'good' : 'bad',
    regime,
    picks: ['AAA'],
    candidate_regimes: candidates,
  }
}

function fixture(): V2BacktestDiagnostics {
  const monthly = [
    month('2024-12-01', 0.1, 0.05, 'BULL', { trend_strength: 'BULL', stress_drawdown: 'BULL' }),
    month('2025-01-01', -0.03, -0.01, 'BEAR', { trend_strength: 'BEAR', stress_drawdown: 'BULL' }),
    month('2025-02-01', 0.04, 0.08, 'BULL', { trend_strength: 'BULL', stress_drawdown: 'BEAR' }),
    month('2025-03-01', 0.06, 0.02, 'BULL', { trend_strength: 'BULL', stress_drawdown: 'BULL' }),
  ]
  return {
    strategy_id: 'momentum_breakout',
    start: '2024-12-01',
    end: '2025-03-01',
    // Intentionally bogus aggregates so a sub-window must recompute, not pass through.
    summary: {
      months: 0,
      beat_months: 0,
      beat_rate: 0,
      strategy_total_return: 0,
      benchmark_total_return: 0,
      excess_total_return: 0,
      avg_excess: 0,
      worst_excess: 0,
      best_excess: 0,
      verdicts: {},
    },
    monthly,
    yearly: [],
    regimes: [],
    regime_candidates: [],
  }
}

describe('buildWindowedDiagnostics', () => {
  it('returns the original payload unchanged for the full period', () => {
    const diag = fixture()
    expect(buildWindowedDiagnostics(diag, 0, diag.monthly.length - 1)).toBe(diag)
  })

  it('recomputes the summary for a sub-window slice', () => {
    const windowed = buildWindowedDiagnostics(fixture(), 1, 2)

    expect(windowed.start).toBe('2025-01-01')
    expect(windowed.end).toBe('2025-02-01')
    expect(windowed.monthly.map((row) => row.date)).toEqual(['2025-01-01', '2025-02-01'])
    expect(windowed.summary.months).toBe(2)
    expect(windowed.summary.beat_months).toBe(0)
    expect(windowed.summary.strategy_total_return).toBeCloseTo(0.0088, 4)
    expect(windowed.summary.benchmark_total_return).toBeCloseTo(0.0692, 4)
    expect(windowed.summary.excess_total_return).toBeCloseTo(-0.0604, 4)
    expect(windowed.summary.avg_excess).toBeCloseTo(-0.03, 4)
    expect(windowed.summary.worst_excess).toBeCloseTo(-0.04, 4)
    expect(windowed.summary.best_excess).toBeCloseTo(-0.02, 4)
    expect(windowed.summary.verdicts).toEqual({ bad: 2 })
  })

  it('recomputes the yearly and regime breakdowns for a sub-window', () => {
    const windowed = buildWindowedDiagnostics(fixture(), 1, 2)

    expect(windowed.yearly.map((row) => row.year)).toEqual([2025])
    expect(windowed.yearly[0].months).toBe(2)

    expect(windowed.regimes.map((row) => row.regime)).toEqual(['BEAR', 'BULL'])
    const bear = windowed.regimes.find((row) => row.regime === 'BEAR')!
    expect(bear.months).toBe(1)
    expect(bear.downside_capture).toBeCloseTo(3, 4)
    expect(bear.upside_capture).toBeNull()
    const bull = windowed.regimes.find((row) => row.regime === 'BULL')!
    expect(bull.upside_capture).toBeCloseTo(0.5, 4)
  })

  it('windows the candidate-regime distribution and agreement', () => {
    const windowed = buildWindowedDiagnostics(fixture(), 1, 2)

    const trend = windowed.regime_candidates.find((c) => c.candidate === 'trend_strength')!
    expect(trend.months).toBe(2)
    expect(trend.distribution).toEqual({ BEAR: 1, BULL: 1 })
    expect(trend.agreement_rate).toBe(1)

    const stress = windowed.regime_candidates.find((c) => c.candidate === 'stress_drawdown')!
    expect(stress.agreement_rate).toBe(0)
    expect(stress.distribution).toEqual({ BEAR: 1, BULL: 1 })
  })
})
