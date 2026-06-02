import { describe, expect, it } from 'vitest'

import { buildRecommendationTrace } from './recommendation-trace'

describe('buildRecommendationTrace', () => {
  it('reads a mature positive track as a strong edge', () => {
    const trace = buildRecommendationTrace({
      days: 30,
      aggregate: {
        n_unique_symbols: 18,
        n_with_return: 18,
        avg_return: 0.118,
        hit_rate: 0.67,
        bench_beat_rate: 0.61,
        avg_bist_return: 0.042,
        bist_period_return: 0.05,
        excess_vs_bist: 0.076,
        n_stopped_out: 0,
      },
      data_maturity: {
        n_distinct_dates: 12,
        oldest_signal_date: '2026-05-01T00:00:00Z',
        newest_signal_date: '2026-05-30T00:00:00Z',
        days_of_history: 29,
        is_mature: true,
        maturity_threshold_days: 7,
      },
    })

    expect(trace.edgeScore).toBeGreaterThanOrEqual(80)
    expect(trace.tone).toBe('strong')
    expect(trace.verdict).toContain('iz pozitif')
    expect(trace.subline).toContain('30g izde 18 tekil hisse')
    expect(trace.metrics[0].label).toBe('Edge')
    expect(trace.metrics[4].label).toBe('İzlenen')
  })

  it('marks immature data as warming even when returns are present', () => {
    const trace = buildRecommendationTrace({
      days: 30,
      aggregate: {
        n_unique_symbols: 3,
        n_with_return: 3,
        avg_return: 0.04,
        hit_rate: 0.67,
        bench_beat_rate: 0.67,
        avg_bist_return: 0.01,
        bist_period_return: 0.01,
        excess_vs_bist: 0.03,
        n_stopped_out: 0,
      },
      data_maturity: {
        n_distinct_dates: 2,
        oldest_signal_date: '2026-05-29T00:00:00Z',
        newest_signal_date: '2026-05-31T00:00:00Z',
        days_of_history: 2,
        is_mature: false,
        maturity_threshold_days: 7,
      },
    })

    expect(trace.tone).toBe('warming')
    expect(trace.verdict).toContain('ısınma')
    expect(trace.maturityPct).toBeCloseTo(2 / 7)
  })
})
