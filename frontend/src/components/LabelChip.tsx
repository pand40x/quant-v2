import { labelMeta } from "../lib/format";
import type { Label } from "../lib/types";

export function LabelChip({
  label,
  className = "",
}: {
  label: Label | string | null | undefined;
  className?: string;
}) {
  const meta = labelMeta(label);
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${meta.chip} ${className}`}
    >
      {meta.tr}
    </span>
  );
}
