import { Info } from "lucide-react";

/** A small info icon that reveals an explanatory tooltip on hover/focus.
 *  Native `title` is set too, so the text is always reachable even if the
 *  styled popover is clipped by an overflow container. */
export function InfoTip({ text, className = "" }: { text: string; className?: string }) {
  if (!text) return null;
  return (
    <span className={`group relative inline-flex align-middle ${className}`}>
      <Info
        className="h-3.5 w-3.5 cursor-help text-slate-400 transition-colors hover:text-slate-600 dark:text-slate-500 dark:hover:text-slate-300"
        tabIndex={0}
        aria-label={text}
      />
      <span
        role="tooltip"
        title={text}
        className="pointer-events-none absolute left-1/2 top-6 z-50 w-64 -translate-x-1/2 rounded-lg border border-slate-200 bg-white p-2.5 text-left text-xs font-normal normal-case leading-snug tracking-normal text-slate-600 opacity-0 shadow-lg transition-opacity duration-150 group-hover:opacity-100 group-focus-within:opacity-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
      >
        {text}
      </span>
    </span>
  );
}
