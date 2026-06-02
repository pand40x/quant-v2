/** Layout-preserving loading placeholders. Replace full-page spinners so the
 *  page shape stays put while data loads (no jarring blank → pop-in). */

export function Skeleton({ className = "" }: { className?: string }) {
  return (
    <div
      className={`animate-pulse rounded-md bg-slate-200/70 dark:bg-slate-800/70 ${className}`}
    />
  );
}

/** A bordered card placeholder with a title line + body block. */
export function SkeletonCard({ className = "", body = "h-40" }: { className?: string; body?: string }) {
  return (
    <div
      className={`rounded-2xl border border-slate-200 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900 ${className}`}
    >
      <Skeleton className="h-4 w-32" />
      <Skeleton className={`mt-4 w-full ${body}`} />
    </div>
  );
}

/** A metric/stat tile placeholder. */
export function SkeletonStat() {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900">
      <Skeleton className="h-3 w-20" />
      <Skeleton className="mt-3 h-8 w-28" />
      <Skeleton className="mt-2 h-3 w-24" />
    </div>
  );
}

/** A table placeholder: header strip + N body rows, inside a card. */
export function SkeletonTable({ rows = 8 }: { rows?: number }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white shadow-card dark:border-slate-800 dark:bg-slate-900">
      <div className="border-b border-slate-100 px-5 py-4 dark:border-slate-800">
        <Skeleton className="h-4 w-40" />
      </div>
      <div className="space-y-2.5 p-5">
        {Array.from({ length: rows }).map((_, i) => (
          <Skeleton key={i} className="h-8 w-full" />
        ))}
      </div>
    </div>
  );
}
