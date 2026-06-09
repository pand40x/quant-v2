import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import ScoreBreakdown from '../ScoreBreakdown'
import type { SignalRow } from '@/lib/api'

const sample: SignalRow = {
  symbol: 'ASELS',
  combined_score: 87,
  label: 'STRONG_BUY',
  last_price: 124.30,
  stop_loss: 116.80,
  take_profit: null,
  exit_reason: null,
  scores: { momentum_12_1: 92, mean_reversion_rsi: 54, vol_filter: 88, fscore: 89 },
  features: {},
  veto_reasons: [],
  regime: 'BULL',
  sector: 'Sanayi',
  return_1d: 0.024,
  return_5d: 0.082,
  return_1m: 0.146,
  suggested_position_pct: null,
}

describe('ScoreBreakdown', () => {
  it('renders combined score', () => {
    render(<ScoreBreakdown signal={sample} />)
    expect(screen.getByText('87')).toBeInTheDocument()
  })

  it('renders both scoring and observability sections with stable slots', () => {
    render(<ScoreBreakdown signal={sample} />)
    // Scoring section renders all 6 scoring factors (even missing ones)
    expect(screen.getByText(/Üretim Skoru/i)).toBeInTheDocument()
    expect(screen.getByText(/Momentum 12-1/)).toBeInTheDocument()
    expect(screen.getByText(/Trend Liderleri/)).toBeInTheDocument()
    expect(screen.getByText(/Residual Momentum/)).toBeInTheDocument()
    // Observability section is rendered with relevant slots
    expect(screen.getByText(/Diagnostik/i)).toBeInTheDocument()
    expect(screen.getByText(/Mean Reversion/)).toBeInTheDocument()
    expect(screen.getByText(/Volatility Filter/)).toBeInTheDocument()
    expect(screen.getAllByText(/Piotroski/).length).toBeGreaterThanOrEqual(1)
  })

  it('shows "—" placeholder for missing scores with a gate-failure note', () => {
    render(<ScoreBreakdown signal={sample} />)
    // Trend Liderleri is a scoring slot, sample has no score and no features →
    // first gate hits "veri yok" path
    expect(screen.getAllByText(/(veri yok|kriter)/i).length).toBeGreaterThanOrEqual(1)
  })

  it('explains which specific gate failed using features dict', () => {
    render(<ScoreBreakdown signal={{
      ...sample,
      features: { return_20d: -0.004, rs60: 1.37, ema50_slope: 0.023, avg_volume_tl: 8_000_000_000 },
    }} />)
    // First failing gate for trend_leaders against these features is return_20d (≤ 0)
    expect(screen.getByText(/20-gün getiri pozitif değil/i)).toBeInTheDocument()
  })

  it('shows a scoring-coverage badge when not all scoring algos contributed', () => {
    render(<ScoreBreakdown signal={{
      ...sample,
      scores: { momentum_12_1: 100 }, // only 1 of 6 production scoring algos (Faz 5)
    }} />)
    expect(screen.getByText(/1\/6 algo/)).toBeInTheDocument()
    expect(screen.getByText(/desteksiz/i)).toBeInTheDocument()
  })

  it('renders experimental filter slots with human labels', () => {
    render(<ScoreBreakdown signal={{
      ...sample,
      scores: {
        ...sample.scores,
        trend_leaders: 81,
        fifty_two_week: 76,
        analyst: 72,
        low_risk_momentum: 69,
        quality_value_momentum: 66,
      },
    }} />)
    expect(screen.getByText(/Trend Liderleri/)).toBeInTheDocument()
    expect(screen.getByText(/52 Hafta/)).toBeInTheDocument()
    expect(screen.getByText(/Analyst Consensus/)).toBeInTheDocument()
    expect(screen.getByText(/Düşük Riskli Momentum/)).toBeInTheDocument()
    expect(screen.getByText(/Kalite-Değer-Momentum/)).toBeInTheDocument()
  })

  it('sector-gates bank_fscore and insurance_fscore to their relevant sectors', () => {
    // Industrial — neither bank_fscore nor insurance_fscore should appear
    const { unmount } = render(<ScoreBreakdown signal={sample} />)
    expect(screen.queryByText(/Bank Quality/)).not.toBeInTheDocument()
    expect(screen.queryByText(/Insurance Quality/)).not.toBeInTheDocument()
    unmount()

    // Bank — bank_fscore visible, piotroski fscore hidden
    render(<ScoreBreakdown signal={{
      ...sample,
      sector: 'Banka',
      scores: { ...sample.scores, bank_fscore: 78 },
    }} />)
    expect(screen.getByText(/Bank Quality/)).toBeInTheDocument()
    expect(screen.queryByText(/Piotroski/)).not.toBeInTheDocument()
  })

  it('shows veto warning when vetoes present', () => {
    render(<ScoreBreakdown signal={{ ...sample, veto_reasons: ['low_quality'] }} />)
    expect(screen.getByText(/Uyarılar/i)).toBeInTheDocument()
    // Human-readable veto label (Turkish), not the raw enum key
    expect(screen.getByText(/Düşük kaliteli bilanço/i)).toBeInTheDocument()
  })
})
