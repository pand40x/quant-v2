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
    // score-weighted portfolio share among today's picks — set by /api/picks only.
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
  /** Phase-F: portfolio allocation share among today's primary picks (sum=1.0).
   * Backed by score_weighted sizing — backtest showed +5.66pp CAGR over
   * equal-weight on the same picks. Populated by /api/picks only. */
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
   * sold at the stop and the money sits in cash. */
  stopped_out?: boolean
  stop_exit_date?: string | null
  /** Month-bounded reference close: past months → month-end close, current
   * month → latest ingested close. Replaces live quotes on historical views. */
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
  weighting: 'equal'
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

export async function fetchPicks(limit = 10, _strategyId: StrategyId = DEFAULT_STRATEGY_ID): Promise<PicksResponse> {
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
  created_at: string
  metrics: V2BacktestMetrics
  benchmark_metrics: V2BacktestMetrics
  rebalances: Array<{ date: string; picks: string[]; ret: number; benchmark_ret: number }>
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

// ---------- Portfolio ----------

export interface WatchlistResponse {
  name: string
  symbols: string[]
  updated_at: string
}

export type PositionSide = 'long' | 'short'

export interface PositionClose {
  quantity: number
  price: number
  date: string
  note: string | null
}

export interface PositionRow {
  id: string
  symbol: string
  side: PositionSide
  initial_quantity: number
  remaining_quantity: number
  entry_price: number
  entry_date: string
  avg_exit_price: number | null
  note: string | null
  is_open: boolean
  current_price: number | null
  realized_abs: number
  realized_pct: number | null
  unrealized_abs: number | null
  unrealized_pct: number | null
  total_abs: number
  total_pct: number | null
  closes: PositionClose[]
}

export interface PositionsResponse {
  positions: PositionRow[]
}

export async function fetchWatchlist(): Promise<WatchlistResponse> {
  const r = await fetch(`${API_BASE}/api/portfolio/watchlist`)
  if (!r.ok) throw new Error(`Watchlist fetch failed: ${r.status}`)
  return r.json() as Promise<WatchlistResponse>
}

export async function addWatchlistSymbol(symbol: string): Promise<WatchlistResponse> {
  const r = await fetch(`${API_BASE}/api/portfolio/watchlist/symbols`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ symbol }),
  })
  if (!r.ok) throw new Error(`Add watchlist symbol failed: ${r.status}`)
  return r.json() as Promise<WatchlistResponse>
}

export async function removeWatchlistSymbol(symbol: string): Promise<WatchlistResponse> {
  const r = await fetch(`${API_BASE}/api/portfolio/watchlist/symbols/${encodeURIComponent(symbol)}`, {
    method: 'DELETE',
  })
  if (!r.ok) throw new Error(`Remove watchlist symbol failed: ${r.status}`)
  return r.json() as Promise<WatchlistResponse>
}

export type PositionStatus = 'open' | 'closed' | 'all'

export async function fetchPositions(status: PositionStatus = 'all'): Promise<PositionsResponse> {
  const r = await fetch(`${API_BASE}/api/portfolio/positions?status=${status}`)
  if (!r.ok) throw new Error(`Positions fetch failed: ${r.status}`)
  return r.json() as Promise<PositionsResponse>
}

export interface OpenPositionInput {
  symbol: string
  quantity: number
  entry_price: number
  entry_date: string
  side?: PositionSide
  note?: string | null
}

export async function openPosition(body: OpenPositionInput): Promise<PositionRow> {
  const r = await fetch(`${API_BASE}/api/portfolio/positions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) throw new Error(`Open position failed: ${r.status}`)
  return r.json() as Promise<PositionRow>
}

export interface ClosePositionInput {
  quantity: number
  price: number
  date: string
  note?: string | null
}

export async function closePosition(positionId: string, body: ClosePositionInput): Promise<PositionRow> {
  const r = await fetch(`${API_BASE}/api/portfolio/positions/${positionId}/closes`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) {
    const detail = await r.text().catch(() => '')
    throw new Error(`Close position failed: ${r.status} ${detail}`)
  }
  return r.json() as Promise<PositionRow>
}

export async function deletePosition(positionId: string): Promise<void> {
  const r = await fetch(`${API_BASE}/api/portfolio/positions/${positionId}`, {
    method: 'DELETE',
  })
  if (!r.ok) throw new Error(`Delete position failed: ${r.status}`)
}

// ---------- Backtest ----------

// ---------- Live Tracking ----------

export interface TrackPick {
  date: string
  symbol: string
  label: 'STRONG_BUY' | 'BUY' | 'HOLD' | 'AVOID'
  combined_score: number
  signal_price: number
  current_price: number | null
  return_since_signal: number | null
  stop_loss: number | null
  stopped_out: boolean
  /** True for the earliest signal date per symbol within the window. Repeat
   * firings of the same symbol on later days have this false, indicating
   * they're audit-only rows (aggregate metrics don't double-count them). */
  is_canonical_entry?: boolean
  sector: string | null
  /** Calendar days since the signal fired (UTC-midnight to today's UTC-midnight).
   * 0 = today's signal. Used by the UI to show a "yeni" badge and to switch
   * the page into "warming up" mode when every pick is age 0. */
  age_days?: number
}

export interface TrackRecommendation {
  date: string
  symbol: string
  label: 'STRONG_BUY' | 'BUY'
  combined_score: number
  signal_price: number
  current_price: number | null
  return_since_signal: number | null
  return_1d: number | null
  sector: string | null
  age_days: number
}

export interface TrackAggregate {
  /** Distinct symbols that had at least one BUY/STRONG_BUY in the window. */
  n_unique_symbols?: number
  n_with_return: number
  avg_return: number | null
  hit_rate: number | null
  /** % of distinct symbols whose since-signal return beat BIST same period. */
  bench_beat_rate?: number | null
  /** Average BIST return matched to each signal's own holding period
   * (signal-date → now). This is the apples-to-apples benchmark that
   * `excess_vs_bist` is computed against. */
  avg_bist_return?: number | null
  /** Cutoff-to-now BIST return (window-anchored, kept for backward compat). */
  bist_period_return: number | null
  excess_vs_bist: number | null
  n_stopped_out: number
}

/** How temporally spread-out the tracked signals are. When `is_mature` is
 * false the frontend switches to an educational "warming up" UI so users
 * with a brand-new system aren't confused by all-zero return rows. */
export interface TrackDataMaturity {
  /** Count of distinct UTC-midnight signal dates inside the response window. */
  n_distinct_dates: number
  oldest_signal_date: string | null
  newest_signal_date: string | null
  /** newest_signal_date − oldest_signal_date, in calendar days. 0 if all
   * signals are on a single day. */
  days_of_history: number
  /** True when `days_of_history >= maturity_threshold_days`. */
  is_mature: boolean
  /** Threshold the backend used (currently 7). Exposed so the UI can render
   * the same number in copy + progress bar. */
  maturity_threshold_days: number
}

/** Latest single-date snapshot of the scanner — label counts as of the most
 * recent compute-signals run. Always present even when there are no
 * historical tracked picks yet. */
export interface TrackLatestSnapshot {
  date: string | null
  n_total: number
  n_strong_buy: number
  n_buy: number
  n_hold: number
  n_avoid: number
}

export interface TrackResponse {
  days: number
  cohort?: 'rolling' | 'latest'
  n_picks: number
  picks: TrackPick[]
  recommendations?: TrackRecommendation[]
  aggregate: TrackAggregate | null
  equity_curve?: EquityPoint[]
  bist_curve?: EquityPoint[]
  hint?: string
  data_maturity?: TrackDataMaturity
  latest_snapshot?: TrackLatestSnapshot
  last_compute_at?: string | null
}

export async function fetchPicksTrack(
  days = 30,
  opts: { slim?: boolean; cohort?: 'rolling' | 'latest'; topN?: number } = {},
): Promise<TrackResponse> {
  // v2 has no /api/picks/track. Synthesize the latest snapshot (which the
  // top-bar MarketPulse chip needs) from the scanner label distribution.
  // Historical tracking (picks/recommendations/equity) isn't available yet → empty.
  const r = await fetch(`${API_BASE}/api/scanner`)
  if (!r.ok) throw new Error(`Track fetch failed: ${r.status}`)
  const d = (await r.json()) as {
    date: string | null
    count?: number
    label_distribution?: Record<string, number>
  }
  const ld = d.label_distribution ?? {}
  const latest_snapshot: TrackLatestSnapshot = {
    date: d.date,
    n_total: d.count ?? 0,
    n_strong_buy: ld.STRONG_BUY ?? 0,
    n_buy: ld.BUY ?? 0,
    n_hold: ld.HOLD ?? 0,
    n_avoid: ld.AVOID ?? 0,
  }
  return {
    days,
    cohort: opts.cohort,
    n_picks: 0,
    picks: [],
    recommendations: [],
    aggregate: null,
    latest_snapshot,
    last_compute_at: d.date,
  }
}

export interface BacktestIntegrity {
  survivorship_status: 'passive' | 'sparse' | 'reasonable'
  survivorship_closed_count: number
  bond_yield_snapshots: number
  bond_yield_earliest_date: string | null
}

export interface MultiRegimeWindow {
  name: string
  since: string
  until: string
  metrics: BacktestMetrics | null
  equity_final: number | null
  benchmark_final: number | null
  error: string | null
}

export interface MultiRegimeResponse {
  strategy: BacktestStrategy
  windows: MultiRegimeWindow[]
  summary: {
    n_windows_tested: number
    n_alpha_positive: number
    n_outperformed_bench: number
  }
}

export interface ConcentrationWarning {
  type: 'sector_concentration' | 'single_name_concentration'
  severity: 'warn' | 'danger'
  sector?: string
  symbol?: string
  pct: number
  message: string
}

export interface ConcentrationBucket {
  sector?: string
  symbol?: string
  market_value: number
  pct: number
}

export interface ConcentrationResponse {
  total_value: number
  by_sector: ConcentrationBucket[]
  by_symbol: ConcentrationBucket[]
  warnings: ConcentrationWarning[]
}

export async function fetchConcentration(): Promise<ConcentrationResponse> {
  const r = await fetch(`${API_BASE}/api/portfolio/concentration`)
  if (!r.ok) throw new Error(`Concentration fetch failed: ${r.status}`)
  return r.json() as Promise<ConcentrationResponse>
}

export async function runMultiRegimeBacktest(
  strategy: BacktestStrategy,
  sectorFilter?: string[],
): Promise<MultiRegimeResponse> {
  const payload: Record<string, unknown> = { strategy }
  if (sectorFilter && sectorFilter.length > 0) {
    payload.sector_filter = sectorFilter
  }
  const r = await fetch(`${API_BASE}/api/backtest/multi-regime`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!r.ok) {
    const t = await r.text()
    throw new Error(`Multi-regime failed: ${r.status} ${t}`)
  }
  return r.json() as Promise<MultiRegimeResponse>
}

export async function fetchBacktestIntegrity(): Promise<BacktestIntegrity> {
  const r = await fetch(`${API_BASE}/api/backtest/integrity`)
  if (!r.ok) throw new Error(`Integrity fetch failed: ${r.status}`)
  return r.json() as Promise<BacktestIntegrity>
}


export type BacktestStrategy = 'momentum' | 'mean_rev' | 'vol_filter' | 'fscore' | 'bank_fscore' | 'insurance_fscore' | 'combined'
export type BacktestRebalance = 'weekly' | 'monthly' | 'quarterly'

export interface BacktestMetrics {
  n_trades: number
  total_return: number
  cagr: number
  sharpe: number
  max_drawdown: number
  hit_rate: number
  /** Fraction of periods where the strategy NET return beat the
   * equal-weight benchmark NET return. In a bull market hit_rate is
   * trivially high; bench_beat_rate measures whether the strategy
   * actively adds value vs holding the universe. */
  bench_beat_rate?: number
  alpha_vs_benchmark: number
  beta_vs_benchmark?: number
}

export interface BacktestAssumptions {
  benchmark: string
  min_adv_try: number
  commission_bps: number
  slippage_bps: number
  risk_free_annual: number
  alpha_methodology: string
  drawdown_basis: string
}

export interface EquityPoint {
  ts: string
  value: number
}

export interface BacktestSingleResult {
  strategy: BacktestStrategy
  since: string
  until: string
  n_top: number
  rebalance: BacktestRebalance
  metrics: BacktestMetrics
  assumptions?: BacktestAssumptions
  equity_curve: EquityPoint[]
  benchmark_curve: EquityPoint[]
  equity_curve_daily?: EquityPoint[]
  trades: Array<Record<string, unknown>>
}

export interface WalkForwardWindow {
  since: string
  until: string
  sharpe: number
  total_return: number
  max_drawdown: number
  hit_rate: number
  alpha_vs_benchmark: number
  n_trades: number
}

export interface BacktestWalkForwardResult {
  n_windows: number
  avg_oos_sharpe: number
  avg_oos_alpha: number
  is_train_sharpe: number
  oos_decay: number | null
  windows: WalkForwardWindow[]
}

export interface BacktestResponse {
  mode: 'single' | 'walk_forward'
  result: BacktestSingleResult | BacktestWalkForwardResult
}

export interface RunBacktestBody {
  strategy: BacktestStrategy
  since: string  // YYYY-MM-DD
  until: string
  n_top: number
  rebalance: BacktestRebalance
  walk_forward: boolean
  /** Restrict the universe to symbols in these sectors. Empty/undefined = no filter (full BIST100). */
  sector_filter?: string[]
}

export async function runBacktest(body: RunBacktestBody): Promise<BacktestResponse> {
  const r = await fetch(`${API_BASE}/api/backtest/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) {
    const detail = await r.text().catch(() => '')
    throw new Error(`Backtest failed: ${r.status} ${detail}`)
  }
  return r.json() as Promise<BacktestResponse>
}

export type StrategyGroup = 'production' | 'variant' | 'single'

export interface StrategyOption {
  id: string
  label: string
  description: string
  group: StrategyGroup
  /** ✦ Production / ◆ A/B varyantı / ● Tek algo / ▸ Deneysel */
  chip: string
  score_key?: string | null
  algorithm_id?: string | null
  is_production?: boolean
}

export const STRATEGY_OPTIONS: StrategyOption[] = [
  // ── PRODUCTION ──────────────────────────────────────────────────────────
  {
    id: 'momentum_breakout',
    label: 'Momentum Breakout (Production)',
    description:
      'Production stratejisi — 6 algoritma, top-12 cohort, sektör cap 2, ATR>5.5 soft ceza.',
    group: 'production',
    chip: '✦ Production',
  },
  // ── TEK ALGORİTMA ────────────────────────────────────────────────────────
  {
    id: 'momentum_only',
    label: 'Momentum',
    description: 'Jegadeesh-Titman 12-1 ay momentum, evren içi yüzdelik sıra.',
    group: 'single',
    chip: '● Tek algo',
  },
  {
    id: 'fscore_only',
    label: 'F-Score Kalite',
    description: 'Piotroski 9-kriter sanayi kalite skoru.',
    group: 'single',
    chip: '● Tek algo',
  },
  {
    id: 'mean_rev_only',
    label: 'Mean Reversion',
    description: 'RSI + 20 günlük Z-skoru (120g dağılım, yeniden kalibre edildi).',
    group: 'single',
    chip: '● Tek algo',
  },
  {
    id: 'bank_fscore_only',
    label: 'Banka F-Score',
    description: 'Banka NPL/CAR oranlı kalite (gerçek BDDK verisi kısıtlı — kullanırken dikkat).',
    group: 'single',
    chip: '● Tek algo',
  },
  {
    id: 'insurance_only',
    label: 'Sigorta Kalite',
    description: 'Sigorta sektör kalite skoru (BIST-kalibre öz sermaye katmanları).',
    group: 'single',
    chip: '● Tek algo',
  },
  {
    id: 'analyst_only',
    label: 'Analist Konsensüsü',
    description: 'Sell-side hedef fiyat + tavsiye karışımı.',
    group: 'single',
    chip: '● Tek algo',
  },
  {
    id: 'vol_filter_only',
    label: 'Düşük Volatilite',
    description: 'Düşük ATR anomalisi (akademik temelli, BIST-kalibre değil).',
    group: 'single',
    chip: '● Tek algo',
  },
  {
    id: 'trend_leaders_only',
    label: 'Trend Liderleri',
    description: 'EMA50/200 + endeks-üstü relatif güç + ADX.',
    group: 'single',
    chip: '▸ Deneysel',
  },
  {
    id: 'fifty_two_week_only',
    label: '52 Hafta Zirvesi',
    description: '52 hafta zirvesine yakınlık + hacim teyidi.',
    group: 'single',
    chip: '▸ Deneysel',
  },
  {
    id: 'volume_breakout_only',
    label: 'Hacimli Kırılım',
    description: '20-gün zirve kırılımı + RVOL ≥1.5 + mum kalitesi.',
    group: 'single',
    chip: '▸ Deneysel',
  },
  {
    id: 'low_risk_momentum_only',
    label: 'Düşük Riskli Momentum',
    description: 'Düşük volatiliteli + düşük drawdown\'lu momentum (return/ATR).',
    group: 'single',
    chip: '▸ Deneysel',
  },
  {
    id: 'quality_value_momentum_only',
    label: 'Kalite-Değer-Momentum',
    description: 'PE düşük + OE yield + momentum karışımı.',
    group: 'single',
    chip: '▸ Deneysel',
  },
]

export interface RunStrategyBacktestBody {
  strategy_id: string
  since: string
  until: string
  n_top: number
  rebalance: BacktestRebalance
  walk_forward: boolean
  sector_filter?: string[]
  min_adv_try?: number
  commission_bps?: number
  slippage_bps?: number
  risk_free_annual?: number
  position_sizing?: 'equal_weight' | 'inverse_vol' | 'score_weighted' | 'capped_equal'
}

export async function runStrategyBacktest(body: RunStrategyBacktestBody): Promise<BacktestResponse> {
  const r = await fetch(`${API_BASE}/api/backtest/run-strategy`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) {
    const detail = await r.text().catch(() => '')
    throw new Error(`Backtest failed: ${r.status} ${detail}`)
  }
  return r.json() as Promise<BacktestResponse>
}

export interface StrategiesCatalogResponse {
  strategies: StrategyOption[]
}

export async function fetchStrategyCatalog(): Promise<StrategiesCatalogResponse> {
  const r = await fetch(`${API_BASE}/api/strategies/catalog`)
  if (!r.ok) throw new Error(`Strategy catalog fetch failed: ${r.status}`)
  return r.json() as Promise<StrategiesCatalogResponse>
}

export interface SectorsResponse {
  sectors: string[]
}

export async function fetchSectors(): Promise<SectorsResponse> {
  const r = await fetch(`${API_BASE}/api/sectors`)
  if (!r.ok) throw new Error(`Sectors fetch failed: ${r.status}`)
  return r.json() as Promise<SectorsResponse>
}

// ---------- Trade Advisor ----------

export type RiskTolerance = 'conservative' | 'balanced' | 'aggressive'
export type TomPosition = 'first_3_trading_days' | 'last_trading_day' | null

export interface TradeAdvisorRequest {
  equity_try: number
  risk_tolerance: RiskTolerance
  max_positions: number
  min_quality_score: number
  label_filter?: Label[]
}

export interface CalendarContext {
  date: string
  day_of_week: string
  is_tom: boolean
  tom_position: TomPosition
  is_strong_tom_month: boolean
  avoid_bist30: boolean
  calendar_multiplier: number
  notes_tr: string[]
}

export interface QualityCheck {
  key: string
  label_tr: string
  passed: boolean
  actual_value: number | null
  threshold: number | null
  explanation_tr: string
}

export interface TradeTicket {
  symbol: string
  sector: string | null
  label: Label
  regime: Regime
  scanner_score: number
  quality_score: number
  quality_checks: QualityCheck[]
  quality_checks_passed: number
  quality_checks_total: number
  entry_price: number
  entry_zone_low: number
  entry_zone_high: number
  entry_time_window_tr: string
  initial_stop: number
  stop_distance_pct: number
  atr_pct: number | null
  stop_source_tr: string
  target_1_price: number
  target_1_r_multiple: number
  target_source_tr: string
  trailing_method_tr: string
  position_size_shares: number
  position_size_try: number
  position_size_pct_of_equity: number
  risk_amount_try: number
  expected_hold_days: number
  max_hold_days: number
  veto_reasons: string[]
  rejection_reasons: string[]
  explanation_tr: string
}

export interface DailyActionItem {
  time_tr: string
  action_tr: string
  severity: 'info' | 'action' | 'warning'
}

export interface PortfolioRiskSummary {
  total_risk_try: number
  total_risk_pct: number
  max_risk_pct: number
  open_position_count: number
  sector_concentration: Record<string, number>
  sector_warnings: string[]
}

export interface MarketBreadth {
  pct_above_50dma: number | null
  pct_above_200dma: number | null
  label_tr: string
}

export interface TradeAdvisorResponse {
  generated_at: string
  request: TradeAdvisorRequest
  signal_date: string | null
  regime: Regime
  regime_summary_tr: string
  calendar_context: CalendarContext
  market_breadth: MarketBreadth | null
  tickets: TradeTicket[]
  rejected: TradeTicket[]
  portfolio_summary: PortfolioRiskSummary
  daily_action_plan: DailyActionItem[]
  weekly_outlook_tr: string
  warnings: string[]
}

export async function fetchTradeAdvisor(body: TradeAdvisorRequest): Promise<TradeAdvisorResponse> {
  const r = await fetch(`${API_BASE}/api/advisor/trade-tickets`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) {
    const detail = await r.text().catch(() => '')
    throw new Error(`Trade Advisor önerisi alınamadı: ${r.status} ${detail}`)
  }
  return r.json() as Promise<TradeAdvisorResponse>
}

// ---------- Ticket Performance (canlı günlük değişim — prev close → current) ----------

export type CurrentSource = 'intraday' | 'daily_close'

export interface TicketPerformanceItem {
  symbol: string
  previous_close: number | null
  previous_close_date: string | null
  current_price: number | null
  current_source: CurrentSource | null
  current_ts: string | null
  change_abs: number | null
  change_pct: number | null
}

export interface TicketPerformanceResponse {
  generated_at: string
  items: TicketPerformanceItem[]
}

export async function fetchTicketPerformance(
  symbols: string[],
): Promise<TicketPerformanceResponse> {
  const r = await fetch(`${API_BASE}/api/advisor/ticket-performance`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ symbols }),
  })
  if (!r.ok) {
    const detail = await r.text().catch(() => '')
    throw new Error(`Performans verisi alınamadı: ${r.status} ${detail}`)
  }
  return r.json() as Promise<TicketPerformanceResponse>
}

// ---------- Trade Advisor Backtest ----------

export interface AdvisorBacktestRequest {
  days: number
  risk_tolerance: RiskTolerance
  min_quality_score: number
  label_filter?: Label[]
}

export interface BacktestStats {
  n_trades: number
  n_winners: number
  n_losers: number
  hit_rate: number | null
  avg_return_pct: number | null
  sum_return_pct: number | null
  avg_hold_days: number | null
  by_outcome: Record<string, number>
}

export interface BacktestTradeResult {
  date: string
  symbol: string
  sector: string | null
  label: Label
  entry_price: number
  stop_loss: number | null
  target_price: number | null
  exit_price: number | null
  outcome: string  // "target_hit" | "stop_hit" | "time_stop" | "no_data"
  hold_days: number
  return_pct: number | null
  was_advisor_pick: boolean
}

export interface AdvisorBacktestResponse {
  request: AdvisorBacktestRequest
  generated_at: string
  start_date: string | null
  end_date: string | null
  n_signal_days: number
  n_total_signals_considered: number
  advisor_stats: BacktestStats
  baseline_stats: BacktestStats
  advisor_alpha_avg_return_pct: number | null
  advisor_alpha_hit_rate: number | null
  sample_trades: BacktestTradeResult[]
  warnings: string[]
}

export async function fetchAdvisorBacktest(body: AdvisorBacktestRequest): Promise<AdvisorBacktestResponse> {
  const r = await fetch(`${API_BASE}/api/advisor/backtest`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) {
    const detail = await r.text().catch(() => '')
    throw new Error(`Advisor backtest çalıştırılamadı: ${r.status} ${detail}`)
  }
  return r.json() as Promise<AdvisorBacktestResponse>
}

// ── Promotion Validator (/validate) ────────────────────────────────────────

export interface BacktestVariant {
  id: string
  label: string
  summary: string
  era?: 'current' | 'pre-phase-e'
  era_warning?: string
}

export interface BacktestVariantsResponse {
  variants: BacktestVariant[]
}

export async function fetchBacktestVariants(): Promise<BacktestVariantsResponse> {
  const r = await fetch(`${API_BASE}/api/strategies/backtest-variants`)
  if (!r.ok) throw new Error(`Backtest varyantları alınamadı: ${r.status}`)
  return r.json() as Promise<BacktestVariantsResponse>
}

export interface MonthlyDiagSummary {
  beat_rate: number
  n_felaket: number
  n_saheser: number
  n_takip_edemedik: number
  total_strategy_pct: number
  total_bist_pct: number
  total_alpha_pct: number
}

export interface MonthlyDiagRow {
  month: string
  period: string
  bist_pct: number
  strategy_pct: number
  alpha_pct: number
  status: string
  note: string
}

export interface MonthlyDiagResponse {
  strategy_id: string
  since: string
  until: string
  months_actual: number
  n_top: number
  summary: MonthlyDiagSummary
  table: MonthlyDiagRow[]
}

export async function fetchMonthlyDiagnostic(
  strategyId: string,
  months = 18,
  nTop = 8,
): Promise<MonthlyDiagResponse> {
  const url = `${API_BASE}/api/backtest/monthly-bist-vs-strategy?strategy_id=${encodeURIComponent(strategyId)}&months=${months}&n_top=${nTop}`
  const r = await fetch(url)
  if (!r.ok) throw new Error(`Aylık tanı alınamadı: ${r.status}`)
  return r.json() as Promise<MonthlyDiagResponse>
}
