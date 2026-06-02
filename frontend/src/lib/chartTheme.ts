import type { Theme } from "./theme";

/** Color palette for lightweight-charts, derived from the current app theme.
 *  Light values mirror the original hardcoded colors so light mode is unchanged. */
export interface ChartPalette {
  background: string;
  text: string;
  grid: string;
  border: string;
  crosshair: string;
  crosshairLabel: string;
  /** equity chart series */
  strategyLine: string;
  benchmarkLine: string;
  /** price (area) chart series */
  areaLine: string;
  areaTop: string;
  areaBottom: string;
}

export function chartTheme(theme: Theme): ChartPalette {
  if (theme === "dark") {
    return {
      background: "#0f172a", // slate-900 (matches dark card)
      text: "#94a3b8", // slate-400
      grid: "#1e293b", // slate-800
      border: "#334155", // slate-700
      crosshair: "#64748b", // slate-500
      crosshairLabel: "#e2e8f0", // slate-200
      strategyLine: "#34d399", // emerald-400
      benchmarkLine: "#64748b", // slate-500
      areaLine: "#38bdf8", // sky-400
      areaTop: "rgba(56, 189, 248, 0.28)",
      areaBottom: "rgba(56, 189, 248, 0.02)",
    };
  }
  return {
    background: "#ffffff",
    text: "#475569", // slate-600
    grid: "#f1f5f9", // slate-100
    border: "#e2e8f0", // slate-200
    crosshair: "#94a3b8", // slate-400
    crosshairLabel: "#0f172a", // slate-900
    strategyLine: "#059669", // emerald-600
    benchmarkLine: "#94a3b8", // slate-400
    areaLine: "#0ea5e9", // sky-500
    areaTop: "rgba(14, 165, 233, 0.22)",
    areaBottom: "rgba(14, 165, 233, 0.02)",
  };
}
