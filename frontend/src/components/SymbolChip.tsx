import { Link } from "react-router-dom";

/** Small clickable symbol chip linking to the stock detail page. */
export function SymbolChip({ symbol }: { symbol: string }) {
  return (
    <Link
      to={`/stocks/${symbol}`}
      className="inline-flex items-center rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono text-xs font-semibold text-slate-700 transition-colors hover:border-slate-300 hover:bg-slate-100"
    >
      {symbol}
    </Link>
  );
}
