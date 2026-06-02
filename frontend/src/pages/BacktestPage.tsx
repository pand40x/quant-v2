import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import {
  pct,
  num,
  trDate,
  signedPct,
  signClass,
  rebalanceVerdict,
} from "../lib/format";
import { Card, CardHeader } from "../components/Card";
import { MetricCard } from "../components/MetricCard";
import { EquityChart } from "../components/EquityChart";
import { SymbolChip } from "../components/SymbolChip";
import { InfoTip } from "../components/InfoTip";
import { TrustPanel } from "../components/TrustPanel";
import { Spinner, ErrorState } from "../components/States";
import { metricDesc } from "../lib/descriptions";
import type { BacktestLatest } from "../lib/types";

function Delta({ value }: { value: number }) {
  return <span className={signClass(value)}>{signedPct(value)}</span>;
}

export default function BacktestPage() {
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["backtest"],
    queryFn: api.backtestLatest,
  });

  if (isLoading) return <Spinner label="Backtest raporu yükleniyor…" />;
  if (isError || !data)
    return <ErrorState error={error} label="Backtest raporu yüklenemedi" />;

  const m = data.metrics;
  const b = data.benchmark_metrics;

  return (
    <div className="space-y-6">
      <Hero data={data} />

      {/* Two-column hero: equity curve (wide, left) + metric stack (right) */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.6fr_1fr]">
        <Card className="p-5">
          <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Sermaye Eğrisi
              </h2>
              <p className="text-sm text-slate-400 dark:text-slate-500">
                1₺ başlangıç · {trDate(data.start)} → {trDate(data.end)}
              </p>
            </div>
            <div className="font-mono text-sm tabular-nums text-slate-500 dark:text-slate-400">
              Son: Strateji{" "}
              <span className="font-semibold text-emerald-600 dark:text-emerald-400">
                {num(m.final_equity)}×
              </span>{" "}
              · BIST100{" "}
              <span className="font-semibold text-slate-600 dark:text-slate-300">
                {num(b.final_equity)}×
              </span>
            </div>
          </div>
          <EquityChart data={data.equity_curve} />
        </Card>

        <HeroMetrics data={data} />
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card className="xl:col-span-1">
          <CardHeader
            title="Strateji vs BIST100"
            subtitle="Tüm dönem metrikleri"
          />
          <ComparisonTable data={data} />
        </Card>

        <Card className="xl:col-span-2">
          <CardHeader
            title="Rebalans Geçmişi"
            subtitle={`${data.rebalances.length} dönem · ${data.rebalance} · en güncel üstte`}
          />
          <RebalancesTable data={data} />
        </Card>
      </div>

      <TrustPanel />
    </div>
  );
}

function Hero({ data }: { data: BacktestLatest }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-gradient-to-br from-white to-slate-50 p-6 shadow-card dark:border-slate-800 dark:from-slate-900 dark:to-slate-950">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <span className="inline-flex items-center rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">
            {data.strategy_id}
          </span>
          <h1 className="mt-3 text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
            Backtest Raporu
          </h1>
          <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
            {trDate(data.start)} → {trDate(data.end)} ·{" "}
            <span className="font-medium text-slate-700 dark:text-slate-200">
              {num(data.years, 2)} yıl
            </span>{" "}
            · İlk {data.top_n} hisse · {data.rebalance} rebalans
          </p>
          <p className="mt-1 text-xs text-slate-400 dark:text-slate-500">
            TRY nominal getiriler · {data.slippage_bps} bps slipaj · Oluşturma:{" "}
            {trDate(data.created_at)}
          </p>
        </div>
        <div className="text-right">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-400 dark:text-slate-500">
            Final Sermaye
          </div>
          <div className="font-mono text-4xl font-bold tabular-nums text-emerald-600 dark:text-emerald-400">
            {num(data.metrics.final_equity)}×
          </div>
          <div className="font-mono text-xs tabular-nums text-slate-400 dark:text-slate-500">
            BIST100: {num(data.benchmark_metrics.final_equity)}×
          </div>
        </div>
      </div>
    </div>
  );
}

function HeroMetrics({ data }: { data: BacktestLatest }) {
  const m = data.metrics;
  const b = data.benchmark_metrics;
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2">
      <MetricCard
        label="CAGR"
        info={metricDesc("cagr")}
        value={pct(m.cagr)}
        valueClass="text-emerald-600 dark:text-emerald-400"
        benchmark={`BIST100: ${pct(b.cagr)}`}
        delta={<Delta value={m.cagr - b.cagr} />}
      />
      <MetricCard
        label="Toplam Getiri"
        info={metricDesc("total_return")}
        value={pct(m.total_return)}
        valueClass="text-emerald-600 dark:text-emerald-400"
        benchmark={`BIST100: ${pct(b.total_return)}`}
        delta={<Delta value={m.total_return - b.total_return} />}
      />
      <MetricCard
        label="Alpha (yıllık)"
        info={metricDesc("alpha_annual")}
        value={pct(m.alpha_annual)}
        valueClass="text-emerald-600 dark:text-emerald-400"
        benchmark={`Beta: ${num(m.beta)}`}
        hint="Endekse göre fazla getiri"
      />
      <MetricCard
        label="Sharpe"
        info={metricDesc("sharpe")}
        value={num(m.sharpe)}
        valueClass="text-slate-900 dark:text-slate-100"
        benchmark={`BIST100: ${num(b.sharpe)}`}
        delta={
          <span className={signClass(m.sharpe - b.sharpe)}>
            {(m.sharpe - b.sharpe > 0 ? "+" : "") + num(m.sharpe - b.sharpe)}
          </span>
        }
      />
      <MetricCard
        label="Maks. Düşüş"
        info={metricDesc("max_drawdown")}
        value={pct(m.max_drawdown)}
        valueClass="text-rose-600 dark:text-rose-400"
        benchmark={`BIST100: ${pct(b.max_drawdown)}`}
        hint={`Kazanma oranı: ${pct(m.win_rate)}`}
      />
    </div>
  );
}

interface Row {
  label: string;
  desc: string;
  s: number | undefined;
  bm: number | undefined;
  fmt: (x: number | undefined) => string;
  /** higher is better → green when strategy wins */
  higherBetter: boolean;
}

function ComparisonTable({ data }: { data: BacktestLatest }) {
  const m = data.metrics;
  const b = data.benchmark_metrics;
  const rows: Row[] = [
    { label: "CAGR", desc: metricDesc("cagr"), s: m.cagr, bm: b.cagr, fmt: (x) => pct(x), higherBetter: true },
    {
      label: "Toplam Getiri",
      desc: metricDesc("total_return"),
      s: m.total_return,
      bm: b.total_return,
      fmt: (x) => pct(x),
      higherBetter: true,
    },
    {
      label: "Volatilite (yıllık)",
      desc: metricDesc("vol_annual"),
      s: m.vol_annual,
      bm: b.vol_annual,
      fmt: (x) => pct(x),
      higherBetter: false,
    },
    { label: "Sharpe", desc: metricDesc("sharpe"), s: m.sharpe, bm: b.sharpe, fmt: (x) => num(x), higherBetter: true },
    {
      label: "Maks. Düşüş",
      desc: metricDesc("max_drawdown"),
      s: m.max_drawdown,
      bm: b.max_drawdown,
      fmt: (x) => pct(x),
      higherBetter: true,
    },
    {
      label: "Kazanma Oranı",
      desc: metricDesc("win_rate"),
      s: m.win_rate,
      bm: b.win_rate,
      fmt: (x) => pct(x),
      higherBetter: true,
    },
    { label: "Beta", desc: metricDesc("beta"), s: m.beta, bm: undefined, fmt: (x) => num(x), higherBetter: false },
    {
      label: "Alpha (yıllık)",
      desc: metricDesc("alpha_annual"),
      s: m.alpha_annual,
      bm: undefined,
      fmt: (x) => pct(x),
      higherBetter: true,
    },
  ];

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-100 text-left text-xs font-semibold uppercase tracking-wide text-slate-400 dark:border-slate-800 dark:text-slate-500">
            <th className="px-5 py-2.5 font-semibold">Metrik</th>
            <th className="px-5 py-2.5 text-right font-semibold">Strateji</th>
            <th className="px-5 py-2.5 text-right font-semibold">BIST100</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const wins =
              r.s !== undefined && r.bm !== undefined
                ? r.higherBetter
                  ? r.s > r.bm
                  : r.s < r.bm
                : undefined;
            return (
              <tr
                key={r.label}
                className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60 dark:border-slate-800/60 dark:hover:bg-slate-800/40"
              >
                <td className="px-5 py-2.5 text-slate-600 dark:text-slate-300">
                  <span className="inline-flex items-center gap-1.5">
                    {r.label}
                    <InfoTip text={r.desc} />
                  </span>
                </td>
                <td
                  className={`px-5 py-2.5 text-right font-mono font-semibold tabular-nums ${
                    wins === true
                      ? "text-emerald-600 dark:text-emerald-400"
                      : "text-slate-900 dark:text-slate-100"
                  }`}
                >
                  {r.fmt(r.s)}
                </td>
                <td className="px-5 py-2.5 text-right font-mono tabular-nums text-slate-400 dark:text-slate-500">
                  {r.bm === undefined ? "—" : r.fmt(r.bm)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function RebalancesTable({ data }: { data: BacktestLatest }) {
  const rows = [...data.rebalances].reverse();
  return (
    <div className="max-h-[520px] overflow-auto">
      <table className="w-full text-sm">
        <thead className="sticky top-0 z-10 bg-white dark:bg-slate-900">
          <tr className="border-b border-slate-100 text-left text-xs font-semibold uppercase tracking-wide text-slate-400 dark:border-slate-800 dark:text-slate-500">
            <th className="px-5 py-2.5 font-semibold">Tarih</th>
            <th className="px-5 py-2.5 font-semibold">Seçimler</th>
            <th className="px-5 py-2.5 text-right font-semibold">Dönem Getiri</th>
            <th className="px-5 py-2.5 text-right font-semibold">BIST100</th>
            <th className="px-5 py-2.5 text-right font-semibold">Değerlendirme</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((rb) => {
            const verdict = rebalanceVerdict(rb.ret, rb.benchmark_ret);
            return (
              <tr
                key={rb.date}
                className="border-b border-slate-50 last:border-0 align-top hover:bg-slate-50/60 dark:border-slate-800/60 dark:hover:bg-slate-800/40"
              >
                <td className="whitespace-nowrap px-5 py-3 font-mono text-xs tabular-nums text-slate-500 dark:text-slate-400">
                  {trDate(rb.date)}
                </td>
                <td className="px-5 py-3">
                  <div className="flex flex-wrap gap-1.5">
                    {rb.picks.map((p) => (
                      <SymbolChip key={p} symbol={p} />
                    ))}
                  </div>
                </td>
                <td
                  className={`whitespace-nowrap px-5 py-3 text-right font-mono font-semibold tabular-nums ${signClass(
                    rb.ret,
                  )}`}
                >
                  {signedPct(rb.ret)}
                </td>
                <td
                  className={`whitespace-nowrap px-5 py-3 text-right font-mono tabular-nums ${signClass(
                    rb.benchmark_ret,
                  )}`}
                >
                  {signedPct(rb.benchmark_ret)}
                </td>
                <td className="whitespace-nowrap px-5 py-3 text-right">
                  <span
                    className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${verdict.className}`}
                  >
                    {verdict.label}
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
