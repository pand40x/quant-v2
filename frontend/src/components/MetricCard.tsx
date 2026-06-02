import type { ReactNode } from "react";
import { StatTile } from "./StatTile";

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

/** Thin wrapper over StatTile, kept for the benchmark+hint footer shape used on
 *  the Backtest page. (Tile chrome lives in StatTile — single source of truth.) */
export function MetricCard({
  label,
  value,
  valueClass,
  benchmark,
  delta,
  hint,
  info,
}: MetricCardProps) {
  const footer =
    benchmark || hint ? (
      <>
        {benchmark ? <div className="font-mono tabular-nums">{benchmark}</div> : null}
        {hint ? <div className={benchmark ? "mt-1" : undefined}>{hint}</div> : null}
      </>
    ) : undefined;
  return (
    <StatTile
      label={label}
      value={value}
      valueClass={valueClass}
      delta={delta}
      info={info}
      footer={footer}
    />
  );
}
