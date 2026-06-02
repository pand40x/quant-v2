import type { ReactNode } from "react";

/**
 * Unified page header (gradient hero). Replaces the three bespoke page-title
 * treatments (Backtest hero / Monitor regime banner / Data Health header) with
 * one consistent shell. `right` holds an optional headline stat or action;
 * `children` allows extra content below the title row.
 */
export function PageHeader({
  title,
  subtitle,
  meta,
  right,
  children,
}: {
  title: ReactNode;
  subtitle?: ReactNode;
  meta?: ReactNode;
  right?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-gradient-to-br from-white to-slate-50 p-6 shadow-card dark:border-slate-800 dark:from-slate-900 dark:to-slate-950">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
            {title}
          </h1>
          {subtitle ? (
            <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
              {subtitle}
            </p>
          ) : null}
          {meta ? (
            <p className="mt-1 text-xs text-slate-400 dark:text-slate-500">{meta}</p>
          ) : null}
        </div>
        {right ? <div className="shrink-0 text-right">{right}</div> : null}
      </div>
      {children}
    </div>
  );
}
