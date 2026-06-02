export type Label = "STRONG_BUY" | "BUY" | "HOLD" | "AVOID";
export type Regime = "BULL" | "BEAR" | "PANIC" | "UNKNOWN" | string;
export type HealthLabel = "green" | "red" | "neutral";

export interface HealthComponents {
  rel_strength_60d: number;
  momentum_20d: number;
  volume_ratio: number;
}

export interface Health {
  score: number;
  label: HealthLabel;
  components: HealthComponents;
}

export interface Signal {
  date: string;
  symbol: string;
  combined_score: number | null;
  label: Label;
  veto_reasons: string[];
  scores: Record<string, number>;
  features: Record<string, number>;
  regime: Regime;
  last_price: number;
  stop_loss: number | null;
  take_profit: number | null;
  suggested_position_pct: number | null;
  sector: string | null;
  health: Health | null;
}

export interface Metrics {
  total_return: number;
  cagr: number;
  vol_annual: number;
  sharpe: number;
  max_drawdown: number;
  win_rate: number;
  n_periods: number;
  final_equity: number;
  beta?: number;
  alpha_annual?: number;
  excess_cagr?: number;
}

export interface EquityPoint {
  date: string;
  strategy: number;
  benchmark: number;
}

export interface Rebalance {
  date: string;
  picks: string[];
  labels: Label[];
  ret: number;
  benchmark_ret: number;
}

export interface BacktestLatest {
  strategy_id: string;
  created_at: string;
  start: string;
  end: string;
  years: number;
  rebalance: string;
  top_n: number;
  slippage_bps: number;
  metrics: Metrics;
  benchmark_metrics: Metrics;
  equity_curve: EquityPoint[];
  rebalances: Rebalance[];
}

export interface PicksResponse {
  date: string;
  regime: Regime;
  top_n: number;
  picks: Signal[];
}

export interface ScannerResponse {
  date: string;
  regime: Regime;
  count: number;
  label_distribution: Record<string, number>;
  signals: Signal[];
}

export interface SectorRow {
  sector: string;
  count: number;
  buy: number;
  avg_score: number;
}

export interface SectorsResponse {
  sectors: SectorRow[];
}

export interface AlgorithmRow {
  id: string;
  weight: number;
  role: string;
}

export interface AlgorithmsResponse {
  strategy: string;
  combiner: string;
  algorithms: AlgorithmRow[];
}

export interface WalkForwardFold {
  fold: number;
  train_period: string;
  test_period: string;
  default_test: Metrics;
  calibrated_test: Metrics;
  weights: Record<string, number>;
}

export interface DeflatedSharpe {
  per_period_sharpe: number;
  n: number;
  skew: number;
  kurtosis: number;
  n_trials: number;
  psr: number;
  dsr: number;
}

export interface CalibrationDecision {
  chosen: string;
  adopt_calibrated: boolean;
  chosen_weights: Record<string, number>;
  deflated_sharpe?: DeflatedSharpe;
  rationale: string;
}

export interface CalibrationLatest {
  created_at: string;
  full_period: string;
  train_period: string;
  test_period: string;
  n_frames: number;
  weights: Record<string, Record<string, number>>;
  train_metrics: Record<string, Metrics>;
  test_metrics: Record<string, Metrics>;
  walk_forward: WalkForwardFold[];
  decision: CalibrationDecision;
}

export interface HistoryPoint {
  date: string;
  close: number;
  volume: number;
}

export interface StockHistoryResponse {
  symbol: string;
  history: HistoryPoint[];
  signal: Signal;
}

// ---- Data Health ----
export type HealthStatus = "green" | "amber" | "red" | "unknown" | "skipped";

export interface Finding {
  check_id: string;
  status: HealthStatus;
  summary_tr: string;
  metric: number | null;
  detail: Record<string, unknown> | null;
}

export interface JobRunView {
  job: string;
  started_at: string | null;
  finished_at: string | null;
  status: string;
  rows: number | null;
  error: string | null;
}

export interface SourceHealth {
  source_id: string;
  name_tr: string;
  role: "input" | "output" | "seed" | string;
  status: HealthStatus;
  collections: string[];
  feeds: string[];
  ingest_cmd: string;
  last_updated: string | null;
  coverage_pct: number | null;
  expected_n: number | null;
  present_n: number | null;
  pit_field: string | null;
  last_job: JobRunView | null;
  findings: Finding[];
}

export interface ManifestSource {
  name_tr: string;
  collection: string;
  desc_tr: string;
  feeds_tr: string[];
}

export interface ManifestGroup {
  group_tr: string;
  sources: ManifestSource[];
}

export interface HealthReport {
  generated_at: string;
  overall: HealthStatus;
  counts: Record<HealthStatus, number>;
  scoring_universe_n: number;
  sources: SourceHealth[];
  manifest: ManifestGroup[];
}
