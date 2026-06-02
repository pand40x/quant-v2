import type { HealthStatus, Label, Regime } from "./types";

const TR = "tr-TR";

/** Format a decimal (0.8401) as a percent string "84.0%". */
export function pct(x: number | null | undefined, digits = 1): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return `${(x * 100).toLocaleString(TR, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })}%`;
}

/** Tabular number with thousands separators. */
export function num(
  x: number | null | undefined,
  digits = 2,
): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return x.toLocaleString(TR, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

/** Integer with thousands separators. */
export function int(x: number | null | undefined): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return Math.round(x).toLocaleString(TR);
}

/** Turkish Lira money "₺X.XX". */
export function money(x: number | null | undefined, digits = 2): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return `₺${x.toLocaleString(TR, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })}`;
}

/** A 0-100 score, one decimal. */
export function score(x: number | null | undefined): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  return x.toLocaleString(TR, {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
}

/** A signed percent with explicit + for positives. */
export function signedPct(x: number | null | undefined, digits = 1): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "—";
  const sign = x > 0 ? "+" : "";
  return `${sign}${pct(x, digits)}`;
}

/** Tailwind text color class for a signed number. */
export function signClass(x: number | null | undefined): string {
  if (x === null || x === undefined || Number.isNaN(x))
    return "text-slate-500 dark:text-slate-400";
  if (x > 0) return "text-emerald-600 dark:text-emerald-400";
  if (x < 0) return "text-rose-600 dark:text-rose-400";
  return "text-slate-600 dark:text-slate-300";
}

export interface LabelMeta {
  tr: string;
  /** chip classes (bg + text + border) */
  chip: string;
  /** strong text color for the score number */
  text: string;
  /** solid accent (e.g. for bars) */
  accent: string;
}

export function labelMeta(label: Label | string | null | undefined): LabelMeta {
  switch (label) {
    case "STRONG_BUY":
      return {
        tr: "GÜÇLÜ AL",
        chip: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/10 dark:text-emerald-300 dark:border-emerald-500/30",
        text: "text-emerald-600 dark:text-emerald-400",
        accent: "bg-emerald-500",
      };
    case "BUY":
      return {
        tr: "AL",
        chip: "bg-green-50 text-green-700 border-green-200 dark:bg-green-500/10 dark:text-green-300 dark:border-green-500/30",
        text: "text-green-600 dark:text-green-400",
        accent: "bg-green-500",
      };
    case "HOLD":
      return {
        tr: "TUT",
        chip: "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/10 dark:text-amber-300 dark:border-amber-500/30",
        text: "text-amber-600 dark:text-amber-400",
        accent: "bg-amber-500",
      };
    case "AVOID":
      return {
        tr: "UZAK DUR",
        chip: "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/10 dark:text-rose-300 dark:border-rose-500/30",
        text: "text-rose-600 dark:text-rose-400",
        accent: "bg-rose-500",
      };
    default:
      return {
        tr: String(label ?? "—"),
        chip: "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
        text: "text-slate-600 dark:text-slate-300",
        accent: "bg-slate-400",
      };
  }
}

export interface RegimeMeta {
  tr: string;
  /** banner classes */
  banner: string;
  dot: string;
}

export function regimeMeta(regime: Regime | null | undefined): RegimeMeta {
  switch (regime) {
    case "BULL":
      return {
        tr: "Boğa",
        banner:
          "bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-500/10 dark:text-emerald-300 dark:border-emerald-500/30",
        dot: "bg-emerald-500",
      };
    case "BEAR":
      return {
        tr: "Ayı",
        banner:
          "bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-500/10 dark:text-amber-300 dark:border-amber-500/30",
        dot: "bg-amber-500",
      };
    case "PANIC":
      return {
        tr: "Panik",
        banner:
          "bg-rose-50 text-rose-800 border-rose-200 dark:bg-rose-500/10 dark:text-rose-300 dark:border-rose-500/30",
        dot: "bg-rose-500",
      };
    default:
      return {
        tr: "Belirsiz",
        banner:
          "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
        dot: "bg-slate-400",
      };
  }
}

export interface VerdictMeta {
  label: string;
  /** chip classes (bg + text + border), light + dark */
  className: string;
}

/** Monthly rebalance verdict, graded on the strategy's period return AND its
 *  excess over the benchmark (excess = ret − benchmarkRet). Thresholds (graded,
 *  worst-case wins so a big absolute loss is never softened by a small excess):
 *    FELAKET  excess <= −8%  OR ret <= −10%
 *    KÖTÜ     excess <= −2%  OR (ret < 0 while benchmark > 0)
 *    ŞAHESER  excess >= +8%  AND ret > 0
 *    İYİ      excess >= +2%
 *    NÖTR     otherwise (−2% < excess < +2%)
 *  Returns are decimals (0.08 = +8%). */
export function rebalanceVerdict(
  ret: number,
  benchmarkRet: number,
): VerdictMeta {
  const excess = ret - benchmarkRet;
  // Worst cases first so a catastrophic absolute loss can't be masked.
  if (excess <= -0.08 || ret <= -0.1)
    return {
      label: "FELAKET",
      className:
        "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/10 dark:text-rose-300 dark:border-rose-500/30",
    };
  if (excess <= -0.02 || (ret < 0 && benchmarkRet > 0))
    return {
      label: "KÖTÜ",
      className:
        "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/10 dark:text-amber-300 dark:border-amber-500/30",
    };
  if (excess >= 0.08 && ret > 0)
    return {
      label: "ŞAHESER",
      className:
        "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/10 dark:text-emerald-300 dark:border-emerald-500/30",
    };
  if (excess >= 0.02)
    return {
      label: "İYİ",
      className:
        "bg-green-50 text-green-700 border-green-200 dark:bg-green-500/10 dark:text-green-300 dark:border-green-500/30",
    };
  return {
    label: "NÖTR",
    className:
      "bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  };
}

/** Format an ISO date "2026-05-04" as "04.05.2026". */
export function trDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const [y, m, d] = iso.split("-");
  if (!y || !m || !d) return iso;
  return `${d}.${m}.${y}`;
}

export interface HealthMeta {
  /** TR status label */
  tr: string;
  /** chip/banner classes (bg + text + border), light + dark */
  chip: string;
  /** solid dot color */
  dot: string;
}

/** Status → style for the Data Health page. Reuses the emerald/amber/rose/slate
 *  palette (no new colors), mirroring labelMeta's light+dark pattern. */
export function healthMeta(status: HealthStatus | string | null | undefined): HealthMeta {
  switch (status) {
    case "green":
      return {
        tr: "Sağlıklı",
        chip: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/10 dark:text-emerald-300 dark:border-emerald-500/30",
        dot: "bg-emerald-500",
      };
    case "amber":
      return {
        tr: "Dikkat",
        chip: "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/10 dark:text-amber-300 dark:border-amber-500/30",
        dot: "bg-amber-500",
      };
    case "red":
      return {
        tr: "Sorun",
        chip: "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/10 dark:text-rose-300 dark:border-rose-500/30",
        dot: "bg-rose-500",
      };
    case "skipped":
      return {
        tr: "Uygulanmaz",
        chip: "bg-slate-100 text-slate-500 border-slate-200 dark:bg-slate-800 dark:text-slate-400 dark:border-slate-700",
        dot: "bg-slate-400",
      };
    default:
      return {
        tr: "Bilinmiyor",
        chip: "bg-slate-100 text-slate-500 border-slate-200 dark:bg-slate-800 dark:text-slate-400 dark:border-slate-700",
        dot: "bg-slate-400",
      };
  }
}

/** TR label for the role of a source. */
export function roleLabel(role: string): string {
  switch (role) {
    case "input":
      return "GİRDİ";
    case "output":
      return "ÇIKTI";
    case "seed":
      return "SEED";
    default:
      return role.toUpperCase();
  }
}

/** Format an ISO datetime "2026-06-02T14:30:00Z" as "02.06.2026 14:30". */
export function trDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const dd = String(d.getDate()).padStart(2, "0");
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const hh = String(d.getHours()).padStart(2, "0");
  const mi = String(d.getMinutes()).padStart(2, "0");
  return `${dd}.${mm}.${d.getFullYear()} ${hh}:${mi}`;
}

/** Color class for a 0-100 score (green high → red low). */
export function scoreClass(s: number | null | undefined): string {
  if (s === null || s === undefined || Number.isNaN(s))
    return "text-slate-400 dark:text-slate-500";
  if (s >= 60) return "text-emerald-600 dark:text-emerald-400";
  if (s >= 45) return "text-green-600 dark:text-green-400";
  if (s >= 30) return "text-amber-600 dark:text-amber-400";
  return "text-rose-600 dark:text-rose-400";
}
