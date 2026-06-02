import type {
  AlgorithmsResponse,
  BacktestLatest,
  CalibrationLatest,
  HealthReport,
  PicksResponse,
  ScannerResponse,
  SectorsResponse,
  StockHistoryResponse,
} from "./types";

export const API_BASE: string =
  import.meta.env.VITE_API_BASE ?? "http://localhost:8011";

async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) {
    throw new Error(`İstek başarısız (${res.status}): ${path}`);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => getJSON<{ status: string; service: string }>("/health"),
  backtestLatest: () => getJSON<BacktestLatest>("/api/backtest/latest"),
  calibrationLatest: () => getJSON<CalibrationLatest>("/api/calibration/latest"),
  picks: () => getJSON<PicksResponse>("/api/picks"),
  scanner: () => getJSON<ScannerResponse>("/api/scanner"),
  sectors: () => getJSON<SectorsResponse>("/api/sectors"),
  algorithms: () => getJSON<AlgorithmsResponse>("/api/algorithms"),
  healthData: () => getJSON<HealthReport>("/api/health/data"),
  stockHistory: (symbol: string) =>
    getJSON<StockHistoryResponse>(
      `/api/stocks/${encodeURIComponent(symbol)}/history`,
    ),
};
