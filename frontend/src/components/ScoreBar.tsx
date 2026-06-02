/** A horizontal 0-100 score bar with a colored fill. */
export function ScoreBar({
  value,
  accent = "bg-slate-900 dark:bg-slate-100",
  trackClass = "bg-slate-100 dark:bg-slate-800",
}: {
  value: number;
  accent?: string;
  trackClass?: string;
}) {
  const clamped = Math.max(0, Math.min(100, value));
  return (
    <div className={`h-2 w-full overflow-hidden rounded-full ${trackClass}`}>
      <div
        className={`h-full rounded-full ${accent}`}
        style={{ width: `${clamped}%` }}
      />
    </div>
  );
}

/** Pick an accent color class for a 0-100 score. */
export function scoreAccent(value: number): string {
  if (value >= 60) return "bg-emerald-500";
  if (value >= 45) return "bg-green-500";
  if (value >= 30) return "bg-amber-500";
  return "bg-rose-400";
}
