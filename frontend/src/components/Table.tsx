import type { ReactNode } from "react";
import { ArrowDownUp } from "lucide-react";

/**
 * Styled table primitives. Encode the row/header/cell classes that were
 * copy-pasted across 6+ tables so density, sticky headers, hover and sort
 * affordances stay consistent. Pages compose these; data/sort logic stays in
 * the page (behavior-preserving DRY of the styling only).
 */

export function Table({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div className={`overflow-x-auto ${className}`}>
      <table className="w-full text-sm">{children}</table>
    </div>
  );
}

export function THead({ children, sticky = false }: { children: ReactNode; sticky?: boolean }) {
  return (
    <thead className={sticky ? "sticky top-0 z-10 bg-white dark:bg-slate-900" : ""}>
      <tr className="border-b border-slate-100 text-left text-xs font-semibold uppercase tracking-wide text-slate-400 dark:border-slate-800 dark:text-slate-500">
        {children}
      </tr>
    </thead>
  );
}

export function Th({
  children,
  align = "left",
  className = "",
}: {
  children?: ReactNode;
  align?: "left" | "right";
  className?: string;
}) {
  return (
    <th
      className={`px-5 py-2.5 font-semibold ${align === "right" ? "text-right" : "text-left"} ${className}`}
    >
      {children}
    </th>
  );
}

export function SortableTh({
  label,
  active,
  onClick,
  align = "left",
}: {
  label: string;
  active: boolean;
  onClick: () => void;
  align?: "left" | "right";
}) {
  return (
    <Th align={align}>
      <button
        type="button"
        onClick={onClick}
        className={`inline-flex items-center gap-1 uppercase tracking-wide transition-colors hover:text-slate-700 dark:hover:text-slate-200 ${active ? "text-slate-700 dark:text-slate-200" : ""}`}
      >
        {label}
        <ArrowDownUp className={`h-3 w-3 ${active ? "opacity-100" : "opacity-30"}`} />
      </button>
    </Th>
  );
}

export function Tr({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <tr
      className={`border-b border-slate-50 last:border-0 hover:bg-slate-50/60 dark:border-slate-800/60 dark:hover:bg-slate-800/40 ${className}`}
    >
      {children}
    </tr>
  );
}

export function Td({
  children,
  align = "left",
  mono = false,
  className = "",
}: {
  children?: ReactNode;
  align?: "left" | "right";
  mono?: boolean;
  className?: string;
}) {
  return (
    <td
      className={`px-5 py-2.5 ${align === "right" ? "text-right" : ""} ${mono ? "font-mono tabular-nums" : ""} ${className}`}
    >
      {children}
    </td>
  );
}
