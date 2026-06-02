import type { ReactNode } from "react";
import { InfoTip } from "./InfoTip";

export type Tone = "neutral" | "ok" | "warn" | "danger";

/** Maps a semantic tone to the value's text color. */
export function toneClass(tone: Tone): string {
  switch (tone) {
    case "ok":
      return "text-emerald-600 dark:text-emerald-400";
    case "warn":
      return "text-amber-600 dark:text-amber-400";
    case "danger":
      return "text-rose-600 dark:text-rose-400";
    default:
      return "text-slate-900 dark:text-slate-100";
  }
}

/**
 * Canonical "labeled number" tile. Unifies the metric/stat tiles that were
 * re-implemented in five places (MetricCard, TrustPanel PlainCard/Stat, etc.).
 *   variant="card"  → bordered standalone tile (big value)
 *   variant="inset" → compact tile inside a panel (smaller value)
 * `valueClass` overrides the tone color when a caller needs a specific color.
 */
export function StatTile({
  label,
  value,
  tone = "neutral",
  valueClass,
  info,
  delta,
  footer,
  variant = "card",
  className = "",
}: {
  label: ReactNode;
  value: ReactNode;
  tone?: Tone;
  valueClass?: string;
  info?: string;
  delta?: ReactNode;
  footer?: ReactNode;
  variant?: "card" | "inset";
  className?: string;
}) {
  const shell =
    variant === "card"
      ? "rounded-2xl border border-slate-200 bg-white p-5 shadow-card transition-shadow hover:shadow-card-hover dark:border-slate-800 dark:bg-slate-900"
      : "rounded-xl border border-slate-100 bg-slate-50/60 p-3 dark:border-slate-800 dark:bg-slate-800/40";
  const valSize = variant === "card" ? "text-3xl" : "text-xl";
  return (
    <div className={`${shell} ${className}`}>
      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-400 dark:text-slate-500">
          {label}
          {info ? <InfoTip text={info} /> : null}
        </span>
        {delta ? <span className="text-xs font-semibold">{delta}</span> : null}
      </div>
      <div
        className={`mt-1.5 font-mono ${valSize} font-bold tabular-nums ${valueClass ?? toneClass(tone)}`}
      >
        {value}
      </div>
      {footer ? (
        <div className="mt-1 text-xs text-slate-400 dark:text-slate-500">{footer}</div>
      ) : null}
    </div>
  );
}
