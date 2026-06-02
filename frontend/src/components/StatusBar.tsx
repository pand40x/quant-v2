import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { regimeMeta, healthMeta, labelMeta, num, trDate } from "../lib/format";

/**
 * Persistent global context strip under the nav. Surfaces the cross-page "pulse"
 * (regime · today's picks · universe size · data health · backtest Sharpe) so the
 * user is always oriented without visiting each page. Queries reuse the same keys
 * as the pages → react-query dedupes them (no extra fetches) and warms caches for
 * faster navigation. Every segment degrades gracefully while its query loads.
 */
export function StatusBar() {
  const scanner = useQuery({ queryKey: ["scanner"], queryFn: api.scanner });
  const backtest = useQuery({ queryKey: ["backtest"], queryFn: api.backtestLatest });
  const health = useQuery({ queryKey: ["health-data"], queryFn: api.healthData });

  const s = scanner.data;
  const rm = s ? regimeMeta(s.regime) : null;
  const strong = s?.label_distribution?.STRONG_BUY ?? 0;
  const buy = s?.label_distribution?.BUY ?? 0;
  const hm = health.data ? healthMeta(health.data.overall) : null;

  return (
    <div className="w-full border-b border-slate-200 bg-slate-50/80 backdrop-blur dark:border-slate-800 dark:bg-slate-950/70">
      <div className="flex w-full flex-wrap items-center gap-x-5 gap-y-1 px-6 py-1.5 text-xs">
        <Item to="/" title="Piyasa rejimi">
          <Dot className={rm?.dot} loading={scanner.isLoading} />
          <span className="text-slate-400 dark:text-slate-500">Rejim</span>
          <span className="font-semibold text-slate-700 dark:text-slate-200">
            {rm?.tr ?? "—"}
          </span>
        </Item>

        <Sep />

        <Item to="/" title="Bugünkü seçim dağılımı">
          <span className={`font-mono font-semibold tabular-nums ${labelMeta("STRONG_BUY").text}`}>
            {s ? strong : "—"}
          </span>
          <span className="text-slate-400 dark:text-slate-500">güçlü al</span>
          <span className={`ml-1 font-mono font-semibold tabular-nums ${labelMeta("BUY").text}`}>
            {s ? buy : "—"}
          </span>
          <span className="text-slate-400 dark:text-slate-500">al</span>
        </Item>

        <Sep />

        <span className="inline-flex items-center gap-1.5" title="Taranan evren">
          <span className="font-mono font-semibold tabular-nums text-slate-700 dark:text-slate-200">
            {s ? s.count : "—"}
          </span>
          <span className="text-slate-400 dark:text-slate-500">hisse tarandı</span>
        </span>

        <Sep />

        <Item to="/veri-sagligi" title="Veri sağlığı genel durumu">
          <Dot className={hm?.dot} loading={health.isLoading} />
          <span className="text-slate-400 dark:text-slate-500">Veri</span>
          <span className="font-semibold text-slate-700 dark:text-slate-200">
            {hm?.tr ?? "—"}
          </span>
        </Item>

        <Sep />

        <Item to="/backtest" title="Standart 3 yıllık backtest">
          <span className="text-slate-400 dark:text-slate-500">Backtest Sharpe</span>
          <span className="font-mono font-semibold tabular-nums text-slate-700 dark:text-slate-200">
            {backtest.data ? num(backtest.data.metrics.sharpe) : "—"}
          </span>
        </Item>

        <span className="ml-auto font-mono tabular-nums text-slate-400 dark:text-slate-500">
          {s ? trDate(s.date) : ""}
        </span>
      </div>
    </div>
  );
}

function Item({ to, title, children }: { to: string; title: string; children: ReactNode }) {
  return (
    <Link
      to={to}
      title={title}
      className="inline-flex items-center gap-1.5 rounded transition-colors hover:opacity-80"
    >
      {children}
    </Link>
  );
}

function Sep() {
  return <span className="h-3 w-px bg-slate-200 dark:bg-slate-700" />;
}

function Dot({ className, loading }: { className?: string; loading?: boolean }) {
  if (!className)
    return (
      <span
        className={`h-2 w-2 rounded-full bg-slate-300 dark:bg-slate-600 ${loading ? "animate-pulse" : ""}`}
      />
    );
  return <span className={`h-2 w-2 rounded-full ${className}`} />;
}
