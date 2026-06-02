/** Human-readable veto reasons. The backend emits raw enum strings
 *  (panic_regime, high_volatility, bear_regime); this maps them to a
 *  label + explanation + severity for the UI. */
export type VetoSeverity = "high" | "medium" | "low";

export interface VetoInfo {
  label: string;
  title: string;
  severity: VetoSeverity;
}

const VETOS: Record<string, VetoInfo> = {
  panic_regime: {
    label: "Panik rejimi",
    title:
      "Piyasa panik rejiminde (sert düşüş / yüksek korku). Birleşik skor güvenlik tavanına çekildi — STRONG_BUY engellenir.",
    severity: "high",
  },
  bear_regime: {
    label: "Ayı rejimi",
    title:
      "Piyasa ayı (düşüş) rejiminde. Birleşik skor 49.99'a sınırlandı; vetolanan aday en çok BUY olabilir, STRONG_BUY olamaz.",
    severity: "medium",
  },
  high_volatility: {
    label: "Yüksek oynaklık",
    title:
      "Hissenin oynaklığı (ATR %) eşik üstünde. Pozisyon riski nedeniyle birleşik skora tavan uygulandı.",
    severity: "medium",
  },
};

export function vetoInfo(key: string): VetoInfo {
  return VETOS[key] ?? { label: key, title: "Bilinmeyen veto nedeni.", severity: "low" };
}

const SEVERITY_CLASS: Record<VetoSeverity, string> = {
  high: "border-rose-300 bg-rose-50 text-rose-700 dark:border-rose-500/40 dark:bg-rose-500/10 dark:text-rose-300",
  medium:
    "border-amber-300 bg-amber-50 text-amber-700 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-300",
  low: "border-slate-300 bg-slate-50 text-slate-600 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-300",
};

export function vetoBadgeClass(sev: VetoSeverity): string {
  return SEVERITY_CLASS[sev];
}
