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

export interface CalibrationDecision {
  chosen: string;
  adopt_calibrated: boolean;
  chosen_weights: Record<string, number>;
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
