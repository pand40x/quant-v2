import { describe, expect, it } from 'vitest'

import { buildBacktestMonthOptions, buildBacktestWindowReport, formatBacktestMonthLabel } from './backtest-window'
import type { V2BacktestBenchmarkSet, V2BacktestLatest } from './api'

function runWithReturns(strategy: number[], benchmark: number[]): V2BacktestLatest {
  const monthDate = (i: number) => {
    const date = new Date(Date.UTC(2025, i, 1))
    return `${date.getUTCFullYear()}-${String(date.getUTCMonth() + 1).padStart(2, '0')}-01`
  }
  const rebalances = strategy.map((ret, i) => ({
    date: monthDate(i),
    picks: [`S${i}`],
    ret,
    benchmark_ret: benchmark[i],
  }))
  return {
    strategy_id: 'momentum_breakout',
    start: '2025-01-01',
    end: '2026-03-01',
    years: strategy.length / 12,
    rebalance: 'monthly',
    top_n: 12,
    sector_cap: 2,
    slippage_bps: 10,
    created_at: '2026-06-05',
    metrics: {
      cagr: 0,
      total_return: 0,
      sharpe: 0,
      max_drawdown: 0,
      win_rate: 0,
      vol_annual: 0,
      final_equity: 1,
    },
    benchmark_metrics: {
      cagr: 0,
      total_return: 0,
      sharpe: 0,
      max_drawdown: 0,
      win_rate: 0,
      vol_annual: 0,
      final_equity: 1,
    },
    rebalances,
    equity_curve: rebalances.reduce<Array<{ date: string; strategy: number; benchmark: number }>>(
      (curve, row) => {
        const prev = curve[curve.length - 1]
        curve.push({
          date: row.date,
          strategy: prev.strategy * (1 + row.ret),
          benchmark: prev.benchmark * (1 + row.benchmark_ret),
        })
        return curve
      },
      [{ date: '2025-01-01', strategy: 1, benchmark: 1 }],
    ),
  }
}

function benchmarkSet(strategyReturns: number[], anchorReturns: number[]): V2BacktestBenchmarkSet {
  return {
    strategy_id: 'momentum_breakout',
    start: '2025-01-01',
    end: '2026-01-01',
    years: strategyReturns.length / 12,
    periods: strategyReturns.length,
    performance_evidence_valid: true,
    notes: ['test'],
    monthly: [],
    items: [
      {
        id: 'strategy',
        label: 'Aylık strateji',
        kind: 'strategy',
        actual_data: true,
        coverage: 1,
        comparison_valid: true,
        metrics: {
          cagr: 0,
          total_return: 0,
          sharpe: 0,
          max_drawdown: 0,
          win_rate: 0,
          vol_annual: 0,
          final_equity: 1,
        },
        comparison: { beat_months: null, beat_rate: null, excess_total_return: null, excess_cagr: null },
        monthly_returns: strategyReturns,
        note_tr: 'strategy',
      },
      {
        id: 'bist100_price',
        label: 'BIST100 fiyat endeksi',
        kind: 'market',
        actual_data: true,
        coverage: 1,
        comparison_valid: true,
        metrics: {
          cagr: 0,
          total_return: 0,
          sharpe: 0,
          max_drawdown: 0,
          win_rate: 0,
          vol_annual: 0,
          final_equity: 1,
        },
        comparison: { beat_months: 0, beat_rate: 0, excess_total_return: 0, excess_cagr: 0 },
        monthly_returns: anchorReturns,
        note_tr: 'anchor',
      },
    ],
  }
}

describe('buildBacktestWindowReport', () => {
  it('uses the daily curve for window max drawdown', () => {
    const run = runWithReturns([0.1], [0.02])
    run.rebalances[0].enter_date = '2025-01-02'
    run.rebalances[0].exit_date = '2025-02-03'
    run.end = '2025-02-03'
    run.equity_curve = [
      { date: '2025-01-01', strategy: 1, benchmark: 1 },
      { date: '2025-01-02', strategy: 1, benchmark: 1 },
      { date: '2025-01-15', strategy: 0.7, benchmark: 0.98 },
      { date: '2025-02-03', strategy: 1.1, benchmark: 1.02 },
    ]

    const report = buildBacktestWindowReport(run, undefined, '1m')

    expect(report.metrics.max_drawdown).toBe(-0.3)
    expect(report.benchmark_metrics.max_drawdown).toBe(-0.02)
  })

  it('builds human month labels for month navigation', () => {
    const run = runWithReturns([0.1, 0.2], [0.0, 0.1])

    const options = buildBacktestMonthOptions(run)

    expect(formatBacktestMonthLabel('2025-02-03')).toBe('Şubat 2025')
    expect(options).toEqual([
      { index: 0, date: '2025-01-01', label: 'Ocak 2025', shortLabel: 'Oca 2025', yearMonth: '2025-01' },
      { index: 1, date: '2025-02-01', label: 'Şubat 2025', shortLabel: 'Şub 2025', yearMonth: '2025-02' },
    ])
  })

  it('defaults the headline window to the last 12 monthly rebalances', () => {
    const run = runWithReturns(
      [0.5, -0.2, ...Array(12).fill(0.01)],
      [0.4, -0.1, ...Array(12).fill(0.005)],
    )

    const report = buildBacktestWindowReport(run, undefined, '1y')

    expect(report.rebalances).toHaveLength(12)
    expect(report.label).toBe('1Y')
    expect(report.metrics.final_equity).toBeCloseTo(1.01 ** 12, 4)
    expect(report.benchmark_metrics.final_equity).toBeCloseTo(1.005 ** 12, 4)
    expect(report.equity_curve[0].strategy).toBe(1)
    expect(report.equity_curve.at(-1)?.benchmark).toBeCloseTo(1.005 ** 12, 4)
    expect(new Set(report.equity_curve.map((point) => point.date)).size).toBe(report.equity_curve.length)
  })

  it('can move the selected end month backward and recompute the same window there', () => {
    const run = runWithReturns(
      [0.01, 0.02, 0.03, 0.04, 0.05],
      [0.005, 0.01, 0.015, 0.02, 0.025],
    )

    const report = buildBacktestWindowReport(run, undefined, '3m', 3)

    expect(report.selectedMonth.label).toBe('Nisan 2025')
    expect(report.rebalances.map((row) => row.ret)).toEqual([0.02, 0.03, 0.04])
    expect(report.periods).toBe(3)
    expect(report.equity_curve.at(-1)?.strategy).toBeCloseTo(1.02 * 1.03 * 1.04, 4)
  })

  it('adds a 1A single-month window and exposes inclusive slice indices', () => {
    const run = runWithReturns(
      [0.01, 0.02, 0.03, 0.04, 0.05],
      [0.005, 0.01, 0.015, 0.02, 0.025],
    )

    const report = buildBacktestWindowReport(run, undefined, '1m', 3)

    expect(report.label).toBe('1A')
    expect(report.periods).toBe(1)
    expect(report.rebalances.map((row) => row.ret)).toEqual([0.04])
    expect(report.startIndex).toBe(3)
    expect(report.endIndex).toBe(3)
    expect(report.metrics.total_return).toBeCloseTo(0.04, 4)
    expect(report.selectedMonth.label).toBe('Nisan 2025')
  })

  it('exposes full-period slice indices for the Tüm window', () => {
    const run = runWithReturns([0.01, 0.02, 0.03], [0.005, 0.01, 0.015])

    const report = buildBacktestWindowReport(run, undefined, 'all')

    expect(report.startIndex).toBe(0)
    expect(report.endIndex).toBe(2)
  })

  it('recomputes benchmark set metrics on the selected window', () => {
    const run = runWithReturns([0.1, 0.2, 0.3, 0.4], [0.0, 0.1, 0.2, 0.5])
    const anchors = benchmarkSet([0.1, 0.2, 0.3, 0.4], [0.0, 0.1, 0.2, 0.5])

    const report = buildBacktestWindowReport(run, anchors, '3m')
    const bist = report.benchmarkSet?.items.find((item) => item.id === 'bist100_price')

    expect(report.rebalances.map((row) => row.ret)).toEqual([0.2, 0.3, 0.4])
    expect(report.benchmarkSet?.periods).toBe(3)
    expect(bist?.monthly_returns).toEqual([0.1, 0.2, 0.5])
    expect(bist?.comparison.beat_months).toBe(2)
    expect(bist?.comparison.beat_rate).toBeCloseTo(0.6667, 4)
  })
})
