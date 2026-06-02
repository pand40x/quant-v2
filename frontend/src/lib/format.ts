import type { Label, Regime } from "./types";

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
  if (x === null || x === undefined || Number.isNaN(x)) return "text-slate-500";
  if (x > 0) return "text-emerald-600";
  if (x < 0) return "text-rose-600";
  return "text-slate-600";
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
        chip: "bg-emerald-50 text-emerald-700 border-emerald-200",
        text: "text-emerald-600",
        accent: "bg-emerald-500",
      };
    case "BUY":
      return {
        tr: "AL",
        chip: "bg-green-50 text-green-700 border-green-200",
        text: "text-green-600",
        accent: "bg-green-500",
      };
    case "HOLD":
      return {
        tr: "TUT",
        chip: "bg-amber-50 text-amber-700 border-amber-200",
        text: "text-amber-600",
        accent: "bg-amber-500",
      };
    case "AVOID":
      return {
        tr: "UZAK DUR",
        chip: "bg-rose-50 text-rose-700 border-rose-200",
        text: "text-rose-600",
        accent: "bg-rose-500",
      };
    default:
      return {
        tr: String(label ?? "—"),
        chip: "bg-slate-100 text-slate-600 border-slate-200",
        text: "text-slate-600",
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
        banner: "bg-emerald-50 text-emerald-800 border-emerald-200",
        dot: "bg-emerald-500",
      };
    case "BEAR":
      return {
        tr: "Ayı",
        banner: "bg-amber-50 text-amber-800 border-amber-200",
        dot: "bg-amber-500",
      };
    case "PANIC":
      return {
        tr: "Panik",
        banner: "bg-rose-50 text-rose-800 border-rose-200",
        dot: "bg-rose-500",
      };
    default:
      return {
        tr: "Belirsiz",
        banner: "bg-slate-100 text-slate-700 border-slate-200",
        dot: "bg-slate-400",
      };
  }
}

/** Format an ISO date "2026-05-04" as "04.05.2026". */
export function trDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const [y, m, d] = iso.split("-");
  if (!y || !m || !d) return iso;
  return `${d}.${m}.${y}`;
}

/** Color class for a 0-100 score (green high → red low). */
export function scoreClass(s: number | null | undefined): string {
  if (s === null || s === undefined || Number.isNaN(s))
    return "text-slate-400";
  if (s >= 60) return "text-emerald-600";
  if (s >= 45) return "text-green-600";
  if (s >= 30) return "text-amber-600";
  return "text-rose-600";
}
