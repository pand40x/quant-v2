import type { ReactNode } from "react";
import { InfoTip } from "./InfoTip";

interface MetricCardProps {
  label: string;
  value: ReactNode;
  /** color class for the big value */
  valueClass?: string;
  /** benchmark comparison line, e.g. "BIST100: 47.5%" */
  benchmark?: ReactNode;
  /** small delta vs benchmark, already colored */
  delta?: ReactNode;
  hint?: ReactNode;
  /** explanatory tooltip text shown next to the label */
  info?: string;
}

export function MetricCard({
  label,
  value,
  valueClass = "text-slate-900 dark:text-slate-100",
  benchmark,
  delta,
  hint,
  info,
}: MetricCardProps) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card transition-shadow hover:shadow-card-hover dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center justify-between">
        <span className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
          {label}
          {info ? <InfoTip text={info} /> : null}
        </span>
        {delta ? (
          <span className="text-xs font-semibold">{delta}</span>
        ) : null}
      </div>
      <div
        className={`mt-2 font-mono text-3xl font-bold tabular-nums ${valueClass}`}
      >
        {value}
      </div>
      {benchmark ? (
        <div className="mt-1.5 font-mono text-xs tabular-nums text-slate-400 dark:text-slate-500">
          {benchmark}
        </div>
      ) : null}
      {hint ? (
        <div className="mt-1 text-xs text-slate-400 dark:text-slate-500">
          {hint}
        </div>
      ) : null}
    </div>
  );
}
