/** Human-friendly Turkish-ish labels for key technical features. */
export const FEATURE_LABELS: Record<string, string> = {
  atr_pct: "ATR %",
  rs60: "Göreli Güç (60g)",
  mom_12_1: "Momentum 12-1",
  mom_3_1: "Momentum 3-1",
  rsi: "RSI",
  adx14: "ADX (14)",
  ret20d: "20g Getiri",
  ret90d: "90g Getiri",
  ema50_slope: "EMA50 Eğim",
  proximity_52w: "52h Yakınlık %",
  rvol_5d: "Göreli Hacim (5g)",
  sector_5d_excess: "Sektör 5g Fazla",
  stock_5d_excess: "Hisse 5g Fazla",
  accel: "İvme",
  ret20d_z: "20g Getiri Z",
  rel_proximity: "Göreli Yakınlık",
  rel_accel: "Göreli İvme",
  stock_40d_ret: "40g Getiri",
};

/** Preferred ordering for the "Teknik özellikler" grid. */
export const FEATURE_ORDER: string[] = [
  "rsi",
  "atr_pct",
  "adx14",
  "rs60",
  "mom_12_1",
  "mom_3_1",
  "ret20d",
  "ret90d",
  "proximity_52w",
  "rvol_5d",
  "ema50_slope",
  "accel",
];

export function featureLabel(key: string): string {
  return FEATURE_LABELS[key] ?? key;
}

/** Friendlier names for scoring algorithms. */
export const ALGO_LABELS: Record<string, string> = {
  momentum_12_1: "Momentum 12-1",
  trend_leaders: "Trend Liderleri",
  fifty_two_week: "52 Hafta Zirve",
  sector_rotation_short: "Sektör Rotasyonu",
  momentum_acceleration: "Momentum İvmesi",
  mean_reversion_rsi: "Ortalama Dönüş (RSI)",
  short_momentum_3_1: "Kısa Momentum 3-1",
  relative_breakout_vs_index: "Endekse Göre Kırılım",
  vol_filter: "Volatilite Filtresi",
  low_risk_momentum: "Düşük Risk Momentum",
  piotroski_fscore: "Piotroski F-Skor",
  analyst_consensus: "Analist Konsensüsü",
  quality_value_momentum: "Kalite-Değer-Momentum",
  value_composite: "Değer (E/P+B/P)",
  gross_profitability: "Brüt Kârlılık",
  low_volatility: "Düşük Volatilite",
  residual_momentum: "Residüel Momentum",
  foreign_flow: "Yabancı Akışı",
  dilution_flag: "Sermaye Sulandırma",
  bank_quality: "Banka Kalitesi",
};

export function algoLabel(id: string): string {
  return ALGO_LABELS[id] ?? id;
}

/** Diagnostic (observability) algos only make sense for some sectors:
 *  bank_quality → banks only; piotroski/qvm → non-bank/insurance industrials
 *  (insurance has no balance-sheet quality factor yet). Price/flow/analyst
 *  diagnostics apply to every sector. Mirrors backend EXCLUDED_SECTORS={Banka,Sigorta}. */
const BANK_ONLY_DIAG = new Set(["bank_quality"]);
const INDUSTRIAL_ONLY_DIAG = new Set([
  "piotroski_fscore",
  "quality_value_momentum",
  "value_composite",
  "gross_profitability",
]);

export function isDiagnosticRelevant(id: string, sector: string | null): boolean {
  const isBank = sector === "Banka";
  const isInsurance = sector === "Sigorta";
  if (BANK_ONLY_DIAG.has(id)) return isBank;
  if (INDUSTRIAL_ONLY_DIAG.has(id)) return !isBank && !isInsurance;
  return true;
}
