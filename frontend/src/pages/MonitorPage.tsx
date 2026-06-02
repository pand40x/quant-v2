import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Search } from "lucide-react";
import { api } from "../lib/api";
import {
  pct,
  score,
  money,
  trDate,
  labelMeta,
  regimeMeta,
  scoreClass,
} from "../lib/format";
import { Card, CardHeader } from "../components/Card";
import { PageHeader } from "../components/PageHeader";
import { LabelChip } from "../components/LabelChip";
import { Table, THead, Th, SortableTh, Tr, Td } from "../components/Table";
import { Skeleton } from "../components/Skeleton";
import { ErrorState, EmptyState } from "../components/States";
import type { ScannerResponse, Signal } from "../lib/types";

const LABEL_ORDER = ["STRONG_BUY", "BUY", "HOLD", "AVOID"];

export default function MonitorPage() {
  const picksQ = useQuery({ queryKey: ["picks"], queryFn: api.picks });
  const scannerQ = useQuery({ queryKey: ["scanner"], queryFn: api.scanner });
  const sectorsQ = useQuery({ queryKey: ["sectors"], queryFn: api.sectors });

  if (picksQ.isLoading || scannerQ.isLoading) return <MonitorSkeleton />;
  if (picksQ.isError || !picksQ.data)
    return (
      <ErrorState
        error={picksQ.error}
        label="Seçimler yüklenemedi"
        onRetry={() => picksQ.refetch()}
      />
    );
  if (scannerQ.isError || !scannerQ.data)
    return (
      <ErrorState
        error={scannerQ.error}
        label="Tarama yüklenemedi"
        onRetry={() => scannerQ.refetch()}
      />
    );

  const picks = picksQ.data;
  const scanner = scannerQ.data;
  const rm = regimeMeta(scanner.regime);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Canlı Monitör"
        subtitle={`Bugünün taraması · ${trDate(scanner.date)}`}
        meta={`${scanner.count} hisse tarandı · İlk ${picks.top_n} seçim`}
        right={
          <div className="flex flex-col items-end gap-1.5">
            <span
              className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-sm font-semibold ${rm.banner}`}
            >
              <span className={`h-2 w-2 rounded-full ${rm.dot}`} />
              {rm.tr}
            </span>
            <span className="text-xs text-slate-400 dark:text-slate-500">
              Piyasa rejimi
            </span>
          </div>
        }
      />

      <section>
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
          En İyi Seçimler
        </h2>
        {picks.picks.length ? (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {picks.picks.map((s) => (
              <PickCard key={s.symbol} s={s} />
            ))}
          </div>
        ) : (
          <Card>
            <EmptyState label="Bugün seçim yok (rejim veya veto nedeniyle olabilir)." />
          </Card>
        )}
      </section>

      <LabelDistribution dist={scanner.label_distribution} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[2fr_1fr]">
        <Card>
          <CardHeader
            title="Tarayıcı"
            subtitle={`${scanner.count} hisse · skora göre sıralı`}
          />
          <ScannerTable scanner={scanner} />
        </Card>

        <Card>
          <CardHeader title="Sektör Görünümü" subtitle="Ortalama skora göre" />
          {sectorsQ.isLoading ? (
            <div className="space-y-2.5 p-5">
              {Array.from({ length: 6 }).map((_, i) => (
                <Skeleton key={i} className="h-8 w-full" />
              ))}
            </div>
          ) : sectorsQ.isError || !sectorsQ.data ? (
            <ErrorState
              error={sectorsQ.error}
              label="Sektörler yüklenemedi"
              onRetry={() => sectorsQ.refetch()}
            />
          ) : (
            <SectorsTable sectors={sectorsQ.data.sectors} />
          )}
        </Card>
      </div>
    </div>
  );
}

function MonitorSkeleton() {
  return (
    <div className="space-y-6">
      <Skeleton className="h-28 w-full rounded-2xl" />
      <div>
        <Skeleton className="mb-3 h-4 w-32" />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton key={i} className="h-44 w-full rounded-2xl" />
          ))}
        </div>
      </div>
      <Skeleton className="h-24 w-full rounded-2xl" />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[2fr_1fr]">
        <Skeleton className="h-96 w-full rounded-2xl" />
        <Skeleton className="h-96 w-full rounded-2xl" />
      </div>
    </div>
  );
}

function PickCard({ s }: { s: Signal }) {
  const meta = labelMeta(s.label);
  return (
    <Link
      to={`/stocks/${s.symbol}`}
      className="group flex flex-col rounded-2xl border border-slate-200 bg-white p-4 shadow-card transition-shadow hover:shadow-card-hover dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex items-start justify-between">
        <div>
          <div className="font-mono text-lg font-bold tracking-tight text-slate-900 group-hover:underline dark:text-slate-100">
            {s.symbol}
          </div>
          <div className="text-xs text-slate-400 dark:text-slate-500">
            {s.sector ?? "—"}
          </div>
        </div>
        <LabelChip label={s.label} />
      </div>

      <div className="mt-3 flex items-end justify-between">
        <div>
          <div className="text-xs font-medium text-slate-400 dark:text-slate-500">
            Skor
          </div>
          <div className={`font-mono text-3xl font-bold tabular-nums ${meta.text}`}>
            {score(s.combined_score)}
          </div>
        </div>
        <div className="text-right">
          <div className="text-xs font-medium text-slate-400 dark:text-slate-500">
            Son Fiyat
          </div>
          <div className="font-mono text-sm font-semibold tabular-nums text-slate-700 dark:text-slate-200">
            {money(s.last_price)}
          </div>
        </div>
      </div>

      <div className="mt-3 grid grid-cols-3 gap-2 border-t border-slate-100 pt-3 text-center dark:border-slate-800">
        <MiniStat label="Pozisyon" value={pct(s.suggested_position_pct)} />
        <MiniStat label="Stop" value={money(s.stop_loss)} valueClass="text-rose-600 dark:text-rose-400" />
        <MiniStat label="Hedef" value={money(s.take_profit)} valueClass="text-emerald-600 dark:text-emerald-400" />
      </div>
    </Link>
  );
}

function MiniStat({
  label,
  value,
  valueClass = "text-slate-700 dark:text-slate-200",
}: {
  label: string;
  value: string;
  valueClass?: string;
}) {
  return (
    <div>
      <div className="text-[10px] uppercase tracking-wide text-slate-400 dark:text-slate-500">
        {label}
      </div>
      <div className={`font-mono text-xs font-semibold tabular-nums ${valueClass}`}>
        {value}
      </div>
    </div>
  );
}

function LabelDistribution({ dist }: { dist: Record<string, number> }) {
  const total = Object.values(dist).reduce((a, b) => a + b, 0) || 1;
  return (
    <Card className="p-5">
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
        Etiket Dağılımı
      </h2>
      <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
        {LABEL_ORDER.map((lbl) => {
          const n = dist[lbl] ?? 0;
          if (!n) return null;
          const meta = labelMeta(lbl);
          return (
            <div
              key={lbl}
              className={meta.accent}
              style={{ width: `${(n / total) * 100}%` }}
              title={`${meta.tr}: ${n}`}
            />
          );
        })}
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {LABEL_ORDER.map((lbl) => {
          const n = dist[lbl] ?? 0;
          const meta = labelMeta(lbl);
          return (
            <span
              key={lbl}
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold ${meta.chip}`}
            >
              {meta.tr}
              <span className="font-mono tabular-nums">{n}</span>
            </span>
          );
        })}
      </div>
    </Card>
  );
}

type SortKey = "score" | "price" | "position" | "symbol";

function ScannerTable({ scanner }: { scanner: ScannerResponse }) {
  const [query, setQuery] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("score");
  const [asc, setAsc] = useState(false);

  const rows = useMemo(() => {
    const q = query.trim().toUpperCase();
    const filtered = q
      ? scanner.signals.filter((s) => s.symbol.toUpperCase().includes(q))
      : scanner.signals;
    const sorted = [...filtered].sort((a, b) => {
      let av: number | string;
      let bv: number | string;
      switch (sortKey) {
        case "symbol":
          av = a.symbol;
          bv = b.symbol;
          break;
        case "price":
          av = a.last_price ?? 0;
          bv = b.last_price ?? 0;
          break;
        case "position":
          av = a.suggested_position_pct ?? 0;
          bv = b.suggested_position_pct ?? 0;
          break;
        default:
          av = a.combined_score ?? -1;
          bv = b.combined_score ?? -1;
      }
      if (typeof av === "string" && typeof bv === "string") {
        return asc ? av.localeCompare(bv) : bv.localeCompare(av);
      }
      return asc ? (av as number) - (bv as number) : (bv as number) - (av as number);
    });
    return sorted;
  }, [scanner.signals, query, sortKey, asc]);

  function toggleSort(key: SortKey) {
    if (sortKey === key) {
      setAsc((v) => !v);
    } else {
      setSortKey(key);
      setAsc(key === "symbol");
    }
  }

  return (
    <div>
      <div className="flex items-center gap-3 px-5 py-3">
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Sembol ara…"
            className="w-full rounded-lg border border-slate-200 bg-slate-50 py-2 pl-9 pr-3 text-sm text-slate-700 outline-none transition focus:border-slate-400 focus:bg-white dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:placeholder:text-slate-500 dark:focus:border-slate-500 dark:focus:bg-slate-800"
          />
        </div>
        <span className="text-xs text-slate-400 dark:text-slate-500">
          {rows.length} sonuç
        </span>
      </div>

      <div className="max-h-[640px] overflow-auto">
        <Table>
          <THead sticky>
            <SortableTh label="Sembol" active={sortKey === "symbol"} onClick={() => toggleSort("symbol")} />
            <Th>Sektör</Th>
            <SortableTh label="Skor" active={sortKey === "score"} onClick={() => toggleSort("score")} align="right" />
            <Th>Etiket</Th>
            <SortableTh label="Son Fiyat" active={sortKey === "price"} onClick={() => toggleSort("price")} align="right" />
            <SortableTh label="Pozisyon %" active={sortKey === "position"} onClick={() => toggleSort("position")} align="right" />
            <Th>Veto</Th>
          </THead>
          <tbody>
            {rows.map((s) => (
              <Tr key={s.symbol}>
                <Td>
                  <Link
                    to={`/stocks/${s.symbol}`}
                    className="font-mono font-semibold text-slate-900 hover:text-sky-600 hover:underline dark:text-slate-100 dark:hover:text-sky-400"
                  >
                    {s.symbol}
                  </Link>
                </Td>
                <Td className="text-slate-500 dark:text-slate-400">{s.sector ?? "—"}</Td>
                <Td align="right" mono className={`font-semibold ${scoreClass(s.combined_score)}`}>
                  {score(s.combined_score)}
                </Td>
                <Td>
                  <LabelChip label={s.label} />
                </Td>
                <Td align="right" mono className="text-slate-700 dark:text-slate-200">
                  {money(s.last_price)}
                </Td>
                <Td align="right" mono className="text-slate-700 dark:text-slate-200">
                  {pct(s.suggested_position_pct)}
                </Td>
                <Td>
                  {s.veto_reasons.length ? (
                    <span className="inline-flex items-center rounded-md border border-rose-200 bg-rose-50 px-2 py-0.5 text-xs font-medium text-rose-600 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300">
                      {s.veto_reasons.join(", ")}
                    </span>
                  ) : (
                    <span className="text-xs text-slate-300 dark:text-slate-600">—</span>
                  )}
                </Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      </div>
    </div>
  );
}

function SectorsTable({
  sectors,
}: {
  sectors: { sector: string; count: number; buy: number; avg_score: number }[];
}) {
  const rows = [...sectors].sort((a, b) => b.avg_score - a.avg_score);
  const maxScore = Math.max(...rows.map((r) => r.avg_score), 1);
  return (
    <Table>
      <THead>
        <Th>Sektör</Th>
        <Th>Ortalama Skor</Th>
        <Th align="right">AL Sayısı</Th>
        <Th align="right">Toplam</Th>
      </THead>
      <tbody>
        {rows.map((r) => (
          <Tr key={r.sector}>
            <Td className="font-medium text-slate-700 dark:text-slate-200">{r.sector}</Td>
            <Td>
              <div className="flex items-center gap-3">
                <span
                  className={`w-12 shrink-0 font-mono text-sm font-semibold tabular-nums ${scoreClass(r.avg_score)}`}
                >
                  {score(r.avg_score)}
                </span>
                <div className="h-2 w-full max-w-[220px] overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                  <div
                    className="h-full rounded-full bg-slate-700 dark:bg-slate-300"
                    style={{ width: `${(r.avg_score / maxScore) * 100}%` }}
                  />
                </div>
              </div>
            </Td>
            <Td align="right" mono className="text-emerald-600 dark:text-emerald-400">
              {r.buy}
            </Td>
            <Td align="right" mono className="text-slate-500 dark:text-slate-400">
              {r.count}
            </Td>
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}
