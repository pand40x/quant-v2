export const API_BASE = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8011'

// ── quant-v2 (:8011) backend adapters ───────────────────────────────────────
// v2 returns richer Signal objects under different keys; map them into the
// shapes this (ported) frontend expects. Fields v2 doesn't carry (1d/5d/1m
// returns) fall back to null — cosmetic only on the pick cards.
interface V2Signal {
  symbol: string
  company_name?: string | null
  combined_score: number
  label: Label
  last_price: number | null
  stop_loss: number | null
  take_profit: number | null
  sector: string | null
  regime: Regime
  veto_reasons?: string[]
  suggested_position_pct?: number | null
  portfolio_weight?: number | null
  return_1d?: number | null
  return_5d?: number | null
  return_1m?: number | null
  scores?: Record<string, number>
  features?: Record<string, number>
  health?: { score: number | null; label: string; components: Record<string, number | null> } | null
}

const SCORE_ALIASES: Record<string, string[]> = {
  momentum_12_1: ['momentum'],
  momentum_acceleration: ['mom_acc'],
  mean_reversion_rsi: ['mean_rev'],
  short_momentum_3_1: ['mom_3_1'],
  piotroski_fscore: ['fscore'],
  analyst_consensus: ['analyst'],
  bank_quality: ['bank_fscore'],
}

function isFiniteScore(v: unknown): v is number {
  return typeof v === 'number' && Number.isFinite(v)
}

function normalizeScores(scores: V2Signal['scores']): Record<string, number> {
  const out: Record<string, number> = { ...(scores ?? {}) }
  for (const [canonical, aliases] of Object.entries(SCORE_ALIASES)) {
    const canonicalScore = out[canonical]
    const aliasScore = aliases.map((key) => out[key]).find(isFiniteScore)
    const value = isFiniteScore(canonicalScore) ? canonicalScore : aliasScore
    if (!isFiniteScore(value)) continue
    out[canonical] = value
    for (const alias of aliases) out[alias] ??= value
  }
  return out
}

function mapV2Health(h: V2Signal['health']): SignalHealth | null {
  if (!h) return null
  const label: HealthLabel = (() => {
    if (typeof h.score === 'number') {
      if (h.score >= 80) return 'strong'
      if (h.score >= 60) return 'healthy'
      if (h.score >= 35) return 'caution'
      return 'deteriorating'
    }
    if (h.label === 'green') return 'strong'
    if (h.label === 'red') return 'deteriorating'
    if (h.label === 'amber' || h.label === 'neutral') return 'caution'
    return 'unknown'
  })()
  return { score: h.score, label, components: h.components ?? {} }
}

function mapV2Signal(s: V2Signal): SignalRow {
  return {
    symbol: s.symbol,
    company_name: s.company_name ?? null,
    combined_score: s.combined_score,
    label: s.label,
    last_price: s.last_price ?? 0,
    stop_loss: s.stop_loss,
    take_profit: s.take_profit,
    exit_reason: null,
    scores: normalizeScores(s.scores),
    features: s.features ?? {},
    veto_reasons: s.veto_reasons ?? [],
    regime: s.regime,
    sector: s.sector,
    return_1d: s.return_1d ?? null,
    return_5d: s.return_5d ?? null,
    return_1m: s.return_1m ?? null,
    suggested_position_pct: s.suggested_position_pct ?? null,
    // Configured portfolio share among today's picks — set by /api/picks only.
    suggested_allocation_pct: s.portfolio_weight ?? null,
    health: mapV2Health(s.health ?? null),
  }
}
export interface HealthResponse {
  status: string
  db_ping_ms: number
  last_ingest_ts: string | null
  last_compute_at: string | null
  stale: boolean
}

export async function fetchHealth(): Promise<HealthResponse> {
  const r = await fetch(`${API_BASE}/health`)
  if (!r.ok) throw new Error(`Health check failed: ${r.status}`)
  const d = (await r.json()) as Partial<HealthResponse> & { status?: string }
  // v2 /health returns {status, service} today; honor richer fields if the
  // backend (or a test double) provides them instead of zeroing them out.
  return {
    status: d.status ?? 'ok',
    db_ping_ms: typeof d.db_ping_ms === 'number' ? d.db_ping_ms : 0,
    last_ingest_ts: d.last_ingest_ts ?? null,
    last_compute_at: d.last_compute_at ?? null,
    stale: d.stale ?? false,
  }
}

export type Label = 'STRONG_BUY' | 'BUY' | 'HOLD' | 'AVOID'
export type Regime = 'BULL' | 'BEAR' | 'PANIC' | 'UNKNOWN'
export type HealthLabel = 'strong' | 'healthy' | 'caution' | 'deteriorating' | 'unknown'

export interface SignalHealth {
  score: number | null
  label: HealthLabel
  components: {
    rel_strength_60d?: number | null
    momentum_20d?: number | null
    trend_quality?: number | null
    drawdown_resilience?: number | null
    volume_ratio?: number | null
    low_volatility?: number | null
  }
}

export interface SignalRow {
  symbol: string
  company_name?: string | null
  combined_score: number
  label: Label
  last_price: number
  stop_loss: number | null
  take_profit: number | null
  exit_reason: string | null
  scores: Record<string, number>
  features: Record<string, number>
  veto_reasons: string[]
  regime: Regime
  sector: string | null
  return_1d: number | null
  return_5d: number | null
  return_1m: number | null
  suggested_position_pct: number | null
  /** Configured portfolio share among today's primary picks (sum=1.0), currently
   * inverse-volatility weighted. Populated by /api/picks only. */
  suggested_allocation_pct?: number | null
  health?: SignalHealth | null
  quote_source?: string | null
  quote_ts?: string | null
  quote_previous_close?: number | null
}

export interface PicksResponse {
  date: string | null
  picks: SignalRow[]
  primary_picks?: SignalRow[]
  supplemental_picks?: SignalRow[]
  summary?: PicksSummary
  last_compute_at?: string | null
}

export interface PicksSummary {
  primary_count: number
  supplemental_count: number
  sector_count: number
  sector_distribution: Record<string, number>
}

interface V2MonthlyStrategyPick extends V2Signal {
  rank: number
  target_weight: number
  entry_price: number | null
  entry_date?: string | null
  entry_basis?: string
  stop_price: number | null
  execution_note?: string
  stopped_out?: boolean
  stop_exit_date?: string | null
  stop_exit_price?: number | null
  period_exit_price?: number | null
  month_end_price?: number | null
}

export interface MonthlyStrategyPick extends SignalRow {
  rank: number
  target_weight: number
  /** t+1 close after the opening snapshot (the first buyable price); falls
   * back to the signal close on fresh months (entry_basis flags which). */
  entry_price: number | null
  entry_date?: string | null
  entry_basis?: string
  stop_price: number | null
  execution_note?: string
  /** Sticky: a past close breached the stop → per the rule the position was
   * sold at that closing price and the money sits in cash. */
  stopped_out?: boolean
  stop_exit_date?: string | null
  stop_exit_price?: number | null
  /** Exact planned t+1 rebalance-exit close for a completed strategy period. */
  period_exit_price?: number | null
  /** Backward-compatible alias of period_exit_price. */
  month_end_price?: number | null
}

export interface MonthlyStrategyCompactPick {
  rank: number
  symbol: string
  company_name?: string | null
  combined_score?: number | null
  label?: Label | null
  sector?: string | null
}

export type MonthlyOperationStatus = 'done' | 'attention' | 'manual'
export type StopMonitorStatus = 'stopped' | 'breached' | 'near' | 'watch' | 'ok' | 'missing'
export type LiquidityRisk = 'low' | 'medium' | 'high'
export type MacroRiskLevel = 'normal' | 'elevated' | 'high'

export interface MonthlyStrategyChecklistItem {
  id: string
  title: string
  status: MonthlyOperationStatus
  detail: string
}

export interface MonthlyStrategyStopRow {
  rank: number | null
  symbol: string
  entry_price: number | null
  current_price: number | null
  stop_price: number | null
  drawdown_from_entry: number | null
  distance_to_stop: number | null
  status: StopMonitorStatus
  action: string
  stopped_out?: boolean
  stop_exit_date?: string | null
  stop_exit_price?: number | null
}

export interface MonthlyStrategyStopMonitor {
  stopped_count?: number
  breached_count: number
  near_count: number
  watch_count: number
  rows: MonthlyStrategyStopRow[]
}

export interface MonthlyStrategyLiquidityRow {
  rank: number | null
  symbol: string
  avg_volume_tl: number | null
  target_order_tl: number | null
  order_adv_pct: number | null
  risk: LiquidityRisk
  note: string
}

export interface MonthlyStrategyLiquidity {
  reference_capital: number
  min_avg_volume_tl: number
  high_risk_count: number
  medium_risk_count: number
  rows: MonthlyStrategyLiquidityRow[]
}

export interface MonthlyStrategyMacroRisk {
  level: MacroRiskLevel
  score: number
  auto_trade: boolean
  exposure_band?: [number, number]
  recommended_action: string
  indicators: Array<{ id: string; label: string; value: string | number | null }>
}

export interface MonthlyStrategyJournal {
  month: string
  status: 'open' | 'closed'
  date?: string
  strategy_ret?: number
  benchmark_ret?: number
  excess_ret?: number
  beat_benchmark?: boolean
  picks?: string[]
  note: string
}

export interface MonthlyStrategyOperations {
  summary: {
    status: 'ok' | 'attention'
    risk_items: string[]
    next_action: string
    generated_at: string
  }
  checklist: MonthlyStrategyChecklistItem[]
  stop_monitor: MonthlyStrategyStopMonitor
  liquidity: MonthlyStrategyLiquidity
  macro_risk: MonthlyStrategyMacroRisk
  monthly_journal: MonthlyStrategyJournal
}

export interface MonthlyStrategyResponse {
  strategy_id: StrategyId
  month: string
  period_exit_date?: string | null
  /** Ascending YYYY-MM list of months that actually have a snapshot — the only
   * months the picker should offer (anything else 404s on the backend). */
  available_months: string[]
  opening_trading_date: string | null
  snapshot_date: string | null
  latest_signal_date: string | null
  opening_snapshot_available: boolean
  regime: Regime | null
  top_n: number
  sector_cap: number
  weighting: 'equal' | 'inverse_vol'
  stop_loss_pct: number
  rebalance_time: string
  execution_rule: string
  risk_rule: string
  cash_rule: string
  picks: MonthlyStrategyPick[]
  current_picks: MonthlyStrategyCompactPick[]
  drift: {
    overlap_count: number
    changed_count: number
    removed_from_latest: string[]
    added_in_latest: string[]
    is_latest_same_snapshot: boolean
  }
  warnings: string[]
  /** Stop on/off A/B from the latest saved horizon snapshot (1-month holding,
   * current engine). Null until the weekly backtest cron has produced one. */
  evidence: {
    baseline_final_equity_x: number
    baseline_cagr: number
    baseline_max_drawdown: number
    baseline_sharpe?: number
    stop_cash_final_equity_x: number
    stop_cash_cagr: number
    stop_cash_max_drawdown: number
    stop_cash_sharpe?: number
    stop_loss_pct?: number
    window?: string
    computed_at?: string
    execution?: string
    /** Nominal annual return assumed for stopped cash while parked in PPF. */
    ppf_annual_assumption?: number
    note: string
  } | null
  operations?: MonthlyStrategyOperations
}

export interface ScannerResponse {
  date: string | null
  rows: SignalRow[]
}

export interface OHLCVBar {
  ts: string
  open: number
  high: number
  low: number
  close: number
  adj_close: number
  volume: number
}

export interface StockHistoryResponse {
  symbol: string
  bars: OHLCVBar[]
}

/** Production strategy ids surfaced in the UI home toggle. */
export type StrategyId = 'momentum_breakout'
export const DEFAULT_STRATEGY_ID: StrategyId = 'momentum_breakout'

export async function fetchPicks(limit = 10, strategyId: StrategyId = DEFAULT_STRATEGY_ID): Promise<PicksResponse> {
  void strategyId
  const params = new URLSearchParams({ limit: String(limit), include_supplemental: 'true' })
  const r = await fetch(`${API_BASE}/api/picks?${params.toString()}`)
  if (!r.ok) throw new Error(`Picks fetch failed: ${r.status}`)
  const d = (await r.json()) as {
    date: string | null
    picks: V2Signal[]
    primary_picks?: V2Signal[]
    supplemental_picks?: V2Signal[]
    summary?: PicksSummary
  }
  const picks = (d.picks ?? []).slice(0, limit).map(mapV2Signal)
  // v2 /picks serves a flat list today; pass richer sector-aware fields
  // through when a future backend (or test double) provides them.
  const primary = d.primary_picks ? d.primary_picks.map(mapV2Signal) : picks
  const supplemental = (d.supplemental_picks ?? []).map(mapV2Signal)
  return {
    date: d.date,
    picks,
    primary_picks: primary,
    supplemental_picks: supplemental,
    summary: d.summary,
    last_compute_at: d.date,
  }
}

function mapMonthlyStrategyPick(pick: V2MonthlyStrategyPick): MonthlyStrategyPick {
  return {
    ...mapV2Signal(pick),
    rank: pick.rank,
    target_weight: pick.target_weight,
    entry_price: pick.entry_price,
    entry_date: pick.entry_date ?? null,
    entry_basis: pick.entry_basis,
    stop_price: pick.stop_price,
    execution_note: pick.execution_note,
    stopped_out: pick.stopped_out ?? false,
    stop_exit_date: pick.stop_exit_date ?? null,
    stop_exit_price: pick.stop_exit_price ?? null,
    period_exit_price: pick.period_exit_price ?? null,
    month_end_price: pick.month_end_price ?? null,
  }
}

export async function fetchMonthlyStrategy(month?: string): Promise<MonthlyStrategyResponse> {
  const qs = month ? `?month=${encodeURIComponent(month)}` : ''
  const r = await fetch(`${API_BASE}/api/strategy/monthly${qs}`, { cache: 'no-store' })
  if (!r.ok) throw new Error(`Aylık strateji alınamadı: ${r.status}`)
  const d = (await r.json()) as Omit<MonthlyStrategyResponse, 'picks'> & {
    picks: V2MonthlyStrategyPick[]
  }
  return { ...d, picks: (d.picks ?? []).map(mapMonthlyStrategyPick) }
}

export async function fetchScanner(opts: {
  minScore?: number
  label?: Label
  limit?: number
  watchlistOnly?: boolean
  strategyId?: StrategyId
} = {}): Promise<ScannerResponse> {
  const params = new URLSearchParams()
  if (opts.minScore !== undefined) params.set('min_score', String(opts.minScore))
  if (opts.label) params.set('label', opts.label)
  if (opts.limit !== undefined) params.set('limit', String(opts.limit))
  const qs = params.toString()
  const r = await fetch(`${API_BASE}/api/scanner${qs ? `?${qs}` : ''}`)
  if (!r.ok) throw new Error(`Scanner fetch failed: ${r.status}`)
  const d = (await r.json()) as { date: string | null; signals: V2Signal[] }
  let rows = (d.signals ?? []).map(mapV2Signal)
  if (opts.minScore !== undefined) rows = rows.filter((x) => x.combined_score >= opts.minScore!)
  if (opts.label) rows = rows.filter((x) => x.label === opts.label)
  if (opts.limit !== undefined) rows = rows.slice(0, opts.limit)
  return { date: d.date, rows }
}

export async function fetchStockHistory(symbol: string, days = 180): Promise<StockHistoryResponse> {
  const params = new URLSearchParams({ days: String(days) })
  const r = await fetch(`${API_BASE}/api/stocks/${encodeURIComponent(symbol)}/history?${params.toString()}`)
  if (!r.ok) throw new Error(`Stock history fetch failed: ${r.status}`)
  const d = (await r.json()) as {
    symbol?: string
    history?: { date: string; close: number; volume: number }[]
  }
  const bars: OHLCVBar[] = (d.history ?? []).map((h) => ({
    ts: h.date,
    open: h.close,
    high: h.close,
    low: h.close,
    close: h.close,
    adj_close: h.close,
    volume: h.volume,
  }))
  return { symbol: d.symbol ?? symbol, bars }
}

export interface StockQuote {
  symbol: string
  price: number
  ts: string | null
  source?: 'intraday' | 'daily_close' | string
  previous_close?: number | null
  change_pct?: number | null
}

export async function fetchStockQuote(symbol: string): Promise<StockQuote> {
  const r = await fetch(`${API_BASE}/api/stocks/${encodeURIComponent(symbol)}/quote`)
  if (!r.ok) {
    if (r.status === 404) throw new Error(`${symbol}: piyasa fiyatı bulunamadı`)
    throw new Error(`Quote fetch failed: ${r.status}`)
  }
  return r.json() as Promise<StockQuote>
}

export interface AlgorithmInfo {
  slug: string
  name: string
  category: string
  version: string
  description: string
  reference: string
  params: Record<string, unknown>
}

export interface AlgorithmsResponse {
  algorithms: AlgorithmInfo[]
}

export async function fetchAlgorithms(): Promise<AlgorithmsResponse> {
  const r = await fetch(`${API_BASE}/api/algorithms`)
  if (!r.ok) throw new Error(`Algorithms fetch failed: ${r.status}`)
  const d = (await r.json()) as { algorithms: { id: string; weight: number; role: string }[] }
  return {
    algorithms: (d.algorithms ?? []).map((a) => ({
      slug: a.id,
      name: a.id,
      category: a.role,
      version: '',
      description: '',
      reference: '',
      params: { weight: a.weight, role: a.role },
    })),
  }
}

// ── v2-only surfaces: Data Health + standard Backtest report ─────────────────
export interface V2Finding {
  check_id: string
  status: string
  summary_tr: string
  metric: number | null
}
export interface V2SourceHealth {
  source_id: string
  name_tr: string
  status: string
  role: string
  collections: string[]
  last_updated: string | null
  coverage_pct: number | null
  present_n: number | null
  expected_n: number | null
  findings: V2Finding[]
}
export interface V2DataHealth {
  generated_at: string
  overall: string
  scoring_universe_n: number
  counts: Record<string, number>
  sources: V2SourceHealth[]
}
export async function fetchDataHealth(): Promise<V2DataHealth> {
  const r = await fetch(`${API_BASE}/api/health/data`)
  if (!r.ok) throw new Error(`Veri sağlığı alınamadı: ${r.status}`)
  return r.json() as Promise<V2DataHealth>
}

export interface V2BacktestMetrics {
  cagr: number
  total_return: number
  sharpe: number
  max_drawdown: number
  win_rate: number
  vol_annual: number
  final_equity: number
  beta?: number
  alpha_annual?: number
}
export interface V2BacktestLatest {
  strategy_id: string
  start: string
  end: string
  years: number
  rebalance: string
  top_n: number
  sector_cap?: number | null
  slippage_bps: number
  risk_adjustments?: {
    atr_score_penalty_above?: number
    atr_score_penalty_per_pct?: number
    high_vol_atr_pct?: number
  }
  methodology?: {
    version?: string
    execution_valid?: boolean
    performance_evidence_valid?: boolean
    universe?: {
      survivorship_safe?: boolean
      sector_history_safe?: boolean
      coverage?: number
    }
  }
  created_at: string
  metrics: V2BacktestMetrics
  benchmark_metrics: V2BacktestMetrics
  rebalances: Array<{
    date: string
    enter_date?: string
    exit_date?: string
    picks: string[]
    ret: number
    benchmark_ret: number
  }>
  equity_curve: Array<{ date: string; strategy: number; benchmark: number }>
}
export async function fetchBacktestLatest(): Promise<V2BacktestLatest> {
  const r = await fetch(`${API_BASE}/api/backtest/latest`)
  if (!r.ok) throw new Error(`Backtest alınamadı: ${r.status}`)
  return r.json() as Promise<V2BacktestLatest>
}

export type V2BenchmarkKind = 'strategy' | 'market' | 'style' | 'macro' | 'hurdle'

export interface V2BenchmarkComparison {
  beat_months: number | null
  beat_rate: number | null
  excess_total_return: number | null
  excess_cagr: number | null
}

export interface V2BenchmarkItem {
  id: string
  label: string
  kind: V2BenchmarkKind
  actual_data: boolean
  coverage: number
  comparison_valid: boolean
  metrics: V2BacktestMetrics
  comparison: V2BenchmarkComparison
  monthly_returns: Array<number | null>
  note_tr: string
  annual_assumption?: number
}

export interface V2BacktestBenchmarkSet {
  strategy_id: string
  start: string | null
  end: string | null
  years: number
  periods: number
  performance_evidence_valid: boolean
  items: V2BenchmarkItem[]
  monthly: Array<Record<string, string | number | null>>
  notes: string[]
}

export async function fetchBacktestBenchmarkSet(): Promise<V2BacktestBenchmarkSet> {
  const r = await fetch(`${API_BASE}/api/backtest/benchmark-set`, { cache: 'no-store' })
  if (!r.ok) throw new Error(`Benchmark seti alınamadı: ${r.status}`)
  return r.json() as Promise<V2BacktestBenchmarkSet>
}

export interface V2BacktestDiagnosticsSummary {
  months: number
  beat_months: number
  beat_rate: number
  strategy_total_return: number
  benchmark_total_return: number
  excess_total_return: number
  avg_excess: number
  worst_excess: number
  best_excess: number
  verdicts: Record<string, number>
}

export interface V2BacktestDiagnosticMonthly {
  date: string
  month: string
  year: number
  strategy_ret: number
  benchmark_ret: number
  excess: number
  beat_benchmark: boolean
  verdict: string
  regime: Regime
  picks: string[]
  /** Per-month alternative regime labels (trend_strength, stress_drawdown).
   * Embedded by the backend so the client can window the candidates panel. */
  candidate_regimes?: Record<string, string>
}

export interface V2BacktestDiagnosticYearly {
  year: number
  months: number
  beat_months: number
  beat_rate: number
  strategy_return: number
  benchmark_return: number
  excess_return: number
  avg_excess: number
}

export interface V2BacktestDiagnosticRegime {
  regime: Regime
  months: number
  beat_months: number
  beat_rate: number
  strategy_return: number
  benchmark_return: number
  excess_return: number
  avg_excess: number
  upside_capture: number | null
  downside_capture: number | null
}

export interface V2BacktestRegimeCandidate {
  candidate: string
  months: number
  agreement_rate: number
  distribution: Record<string, number>
}

export interface V2BacktestDiagnostics {
  strategy_id: string
  start: string | null
  end: string | null
  summary: V2BacktestDiagnosticsSummary
  monthly: V2BacktestDiagnosticMonthly[]
  yearly: V2BacktestDiagnosticYearly[]
  regimes: V2BacktestDiagnosticRegime[]
  regime_candidates: V2BacktestRegimeCandidate[]
}

export async function fetchBacktestDiagnosticsLatest(): Promise<V2BacktestDiagnostics> {
  const r = await fetch(`${API_BASE}/api/backtest/diagnostics/latest`)
  if (!r.ok) throw new Error(`Backtest tanısı alınamadı: ${r.status}`)
  return r.json() as Promise<V2BacktestDiagnostics>
}

export interface V2Calibration {
  n_frames: number
  train_period: string
  test_period: string
  train_metrics: Record<string, { sharpe: number; cagr: number }>
  test_metrics: Record<string, { sharpe: number; cagr: number }>
  decision: {
    chosen: string
    adopt_calibrated: boolean
    rationale: string
    deflated_sharpe?: { psr: number; dsr: number; n_trials: number } | null
  }
}
export async function fetchCalibrationLatest(): Promise<V2Calibration> {
  const r = await fetch(`${API_BASE}/api/calibration/latest`)
  if (!r.ok) throw new Error(`Kalibrasyon alınamadı: ${r.status}`)
  return r.json() as Promise<V2Calibration>
}

export interface LiveQuote {
  price: number
  previous_close: number | null
  change_pct: number | null
  source: string
  ts?: string | null
}
/** Batch live(ish) quotes → map keyed by symbol. Returns {} on failure so the
 * caller transparently falls back to the signal's daily price. */
export async function fetchQuotes(symbols: string[]): Promise<Record<string, LiveQuote>> {
  if (!symbols.length) return {}
  try {
    const r = await fetch(`${API_BASE}/api/quotes?symbols=${encodeURIComponent(symbols.join(','))}`)
    if (!r.ok) return {}
    const d = (await r.json()) as {
      quotes: Array<{ symbol: string; price: number; previous_close: number | null; change_pct: number | null; source: string; ts?: string | null }>
    }
    const m: Record<string, LiveQuote> = {}
    for (const q of d.quotes) {
      m[q.symbol] = { price: q.price, previous_close: q.previous_close, change_pct: q.change_pct, source: q.source, ts: q.ts ?? null }
    }
    return m
  } catch {
    return {}
  }
}

// ---------- Live Tracking ----------

export interface MarketPulseSnapshot {
  date: string | null
  n_total: number
  n_strong_buy: number
  n_buy: number
  n_hold: number
  n_avoid: number
}

export async function fetchMarketPulseSnapshot(): Promise<MarketPulseSnapshot> {
  const r = await fetch(`${API_BASE}/api/scanner`)
  if (!r.ok) throw new Error(`Market pulse fetch failed: ${r.status}`)
  const d = (await r.json()) as {
    date: string | null
    count?: number
    label_distribution?: Record<string, number>
  }
  const ld = d.label_distribution ?? {}
  return {
    date: d.date,
    n_total: d.count ?? 0,
    n_strong_buy: ld.STRONG_BUY ?? 0,
    n_buy: ld.BUY ?? 0,
    n_hold: ld.HOLD ?? 0,
    n_avoid: ld.AVOID ?? 0,
  }
}
