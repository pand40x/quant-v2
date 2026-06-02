import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ArrowDownUp, Search } from "lucide-react";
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
import { LabelChip } from "../components/LabelChip";
import { Spinner, ErrorState } from "../components/States";
import type { ScannerResponse, Signal } from "../lib/types";

const LABEL_ORDER = ["STRONG_BUY", "BUY", "HOLD", "AVOID"];

export default function MonitorPage() {
  const picksQ = useQuery({ queryKey: ["picks"], queryFn: api.picks });
  const scannerQ = useQuery({ queryKey: ["scanner"], queryFn: api.scanner });
  const sectorsQ = useQuery({ queryKey: ["sectors"], queryFn: api.sectors });

  if (picksQ.isLoading || scannerQ.isLoading)
    return <Spinner label="Canlı tarama yükleniyor…" />;
  if (picksQ.isError || !picksQ.data)
    return <ErrorState error={picksQ.error} label="Seçimler yüklenemedi" />;
  if (scannerQ.isError || !scannerQ.data)
    return <ErrorState error={scannerQ.error} label="Tarama yüklenemedi" />;

  const picks = picksQ.data;
  const scanner = scannerQ.data;
  const rm = regimeMeta(scanner.regime);

  return (
    <div className="space-y-6">
      <div
        className={`flex flex-wrap items-center justify-between gap-3 rounded-2xl border px-5 py-4 ${rm.banner}`}
      >
        <div className="flex items-center gap-3">
          <span className={`h-2.5 w-2.5 rounded-full ${rm.dot}`} />
          <div>
            <div className="text-xs font-semibold uppercase tracking-wide opacity-70">
              Piyasa Rejimi
            </div>
            <div className="text-lg font-bold">{rm.tr}</div>
          </div>
        </div>
        <div className="text-right text-sm">
          <div className="font-semibold">{trDate(scanner.date)}</div>
          <div className="opacity-70">
            {scanner.count} hisse tarandı · İlk {picks.top_n} seçim
          </div>
        </div>
      </div>

      <section>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
            En İyi Seçimler
          </h2>
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {picks.picks.map((s) => (
            <PickCard key={s.symbol} s={s} />
          ))}
        </div>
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
            <Spinner label="Sektörler yükleniyor…" />
          ) : sectorsQ.isError || !sectorsQ.data ? (
            <ErrorState error={sectorsQ.error} label="Sektörler yüklenemedi" />
          ) : (
            <SectorsTable sectors={sectorsQ.data.sectors} />
          )}
        </Card>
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
        <div>
          <div className="text-[10px] uppercase tracking-wide text-slate-400 dark:text-slate-500">
            Pozisyon
          </div>
          <div className="font-mono text-xs font-semibold tabular-nums text-slate-700 dark:text-slate-200">
            {pct(s.suggested_position_pct)}
          </div>
        </div>
        <div>
          <div className="text-[10px] uppercase tracking-wide text-slate-400 dark:text-slate-500">
            Stop
          </div>
          <div className="font-mono text-xs font-semibold tabular-nums text-rose-600 dark:text-rose-400">
            {money(s.stop_loss)}
          </div>
        </div>
        <div>
          <div className="text-[10px] uppercase tracking-wide text-slate-400 dark:text-slate-500">
            Hedef
          </div>
          <div className="font-mono text-xs font-semibold tabular-nums text-emerald-600 dark:text-emerald-400">
            {money(s.take_profit)}
          </div>
        </div>
      </div>
    </Link>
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
        <table className="w-full text-sm">
          <thead className="sticky top-0 z-10 bg-white dark:bg-slate-900">
            <tr className="border-y border-slate-100 text-left text-xs font-semibold uppercase tracking-wide text-slate-400 dark:border-slate-800 dark:text-slate-500">
              <SortableTh
                label="Sembol"
                active={sortKey === "symbol"}
                onClick={() => toggleSort("symbol")}
              />
              <th className="px-5 py-2.5 font-semibold">Sektör</th>
              <SortableTh
                label="Skor"
                active={sortKey === "score"}
                onClick={() => toggleSort("score")}
                align="right"
              />
              <th className="px-5 py-2.5 font-semibold">Etiket</th>
              <SortableTh
                label="Son Fiyat"
                active={sortKey === "price"}
                onClick={() => toggleSort("price")}
                align="right"
              />
              <SortableTh
                label="Pozisyon %"
                active={sortKey === "position"}
                onClick={() => toggleSort("position")}
                align="right"
              />
              <th className="px-5 py-2.5 font-semibold">Veto</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((s) => (
              <tr
                key={s.symbol}
                className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60 dark:border-slate-800/60 dark:hover:bg-slate-800/40"
              >
                <td className="px-5 py-2.5">
                  <Link
                    to={`/stocks/${s.symbol}`}
                    className="font-mono font-semibold text-slate-900 hover:text-sky-600 hover:underline dark:text-slate-100 dark:hover:text-sky-400"
                  >
                    {s.symbol}
                  </Link>
                </td>
                <td className="px-5 py-2.5 text-slate-500 dark:text-slate-400">
                  {s.sector ?? "—"}
                </td>
                <td
                  className={`px-5 py-2.5 text-right font-mono font-semibold tabular-nums ${scoreClass(
                    s.combined_score,
                  )}`}
                >
                  {score(s.combined_score)}
                </td>
                <td className="px-5 py-2.5">
                  <LabelChip label={s.label} />
                </td>
                <td className="px-5 py-2.5 text-right font-mono tabular-nums text-slate-700 dark:text-slate-200">
                  {money(s.last_price)}
                </td>
                <td className="px-5 py-2.5 text-right font-mono tabular-nums text-slate-700 dark:text-slate-200">
                  {pct(s.suggested_position_pct)}
                </td>
                <td className="px-5 py-2.5">
                  {s.veto_reasons.length ? (
                    <span className="inline-flex items-center rounded-md border border-rose-200 bg-rose-50 px-2 py-0.5 text-xs font-medium text-rose-600 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300">
                      {s.veto_reasons.join(", ")}
                    </span>
                  ) : (
                    <span className="text-xs text-slate-300 dark:text-slate-600">—</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function SortableTh({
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
    <th
      className={`px-5 py-2.5 font-semibold ${align === "right" ? "text-right" : "text-left"}`}
    >
      <button
        type="button"
        onClick={onClick}
        className={`inline-flex items-center gap-1 uppercase tracking-wide transition-colors hover:text-slate-700 dark:hover:text-slate-200 ${
          active ? "text-slate-700 dark:text-slate-200" : ""
        }`}
      >
        {label}
        <ArrowDownUp className={`h-3 w-3 ${active ? "opacity-100" : "opacity-30"}`} />
      </button>
    </th>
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
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-100 text-left text-xs font-semibold uppercase tracking-wide text-slate-400 dark:border-slate-800 dark:text-slate-500">
            <th className="px-5 py-2.5 font-semibold">Sektör</th>
            <th className="px-5 py-2.5 font-semibold">Ortalama Skor</th>
            <th className="px-5 py-2.5 text-right font-semibold">AL Sayısı</th>
            <th className="px-5 py-2.5 text-right font-semibold">Toplam</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr
              key={r.sector}
              className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60 dark:border-slate-800/60 dark:hover:bg-slate-800/40"
            >
              <td className="px-5 py-2.5 font-medium text-slate-700 dark:text-slate-200">
                {r.sector}
              </td>
              <td className="px-5 py-2.5">
                <div className="flex items-center gap-3">
                  <span
                    className={`w-12 shrink-0 font-mono text-sm font-semibold tabular-nums ${scoreClass(
                      r.avg_score,
                    )}`}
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
              </td>
              <td className="px-5 py-2.5 text-right font-mono tabular-nums text-emerald-600 dark:text-emerald-400">
                {r.buy}
              </td>
              <td className="px-5 py-2.5 text-right font-mono tabular-nums text-slate-500 dark:text-slate-400">
                {r.count}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
