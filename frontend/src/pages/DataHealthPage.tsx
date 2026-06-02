import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, Database, RefreshCw } from "lucide-react";
import { api } from "../lib/api";
import { healthMeta, pct, roleLabel, trDate, trDateTime } from "../lib/format";
import { Card } from "../components/Card";
import { Spinner, ErrorState } from "../components/States";
import type { Finding, HealthReport, ManifestGroup, SourceHealth } from "../lib/types";

/** TR labels for check ids (missing_factor:<algo> handled separately). */
const CHECK_TR: Record<string, string> = {
  existence: "Varlık",
  coverage: "Kapsam",
  freshness: "Tazelik",
  schema_range: "Şema/aralık",
  pit_present: "PIT damgası",
  pit_sanity: "PIT tutarlılık",
  cross_validation: "Çapraz doğrulama",
  job_run: "Cron koşusu",
};

function checkLabel(id: string): string {
  if (id.startsWith("missing_factor:")) return `Faktör kapsamı (${id.split(":")[1]})`;
  return CHECK_TR[id] ?? id;
}

function StatusDot({ status }: { status: string }) {
  return <span className={`inline-block h-2.5 w-2.5 shrink-0 rounded-full ${healthMeta(status).dot}`} />;
}

function StatusChip({ status }: { status: string }) {
  const m = healthMeta(status);
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${m.chip}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${m.dot}`} />
      {m.tr}
    </span>
  );
}

export default function DataHealthPage() {
  const { data, isLoading, isError, error, refetch, isFetching } = useQuery({
    queryKey: ["health-data"],
    queryFn: api.healthData,
    staleTime: 30_000,
  });

  if (isLoading) return <Spinner label="Veri sağlığı yükleniyor…" />;
  if (isError || !data)
    return <ErrorState error={error} label="Veri sağlığı raporu yüklenemedi" />;

  return (
    <div className="space-y-6">
      <Header data={data} onRefresh={() => refetch()} refreshing={isFetching} />
      <Overall data={data} />
      <ManifestPanel groups={data.manifest} />
      <div>
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
          Kaynaklar
        </h2>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 xl:grid-cols-3">
          {data.sources.map((s) => (
            <SourceCard key={s.source_id} src={s} />
          ))}
        </div>
      </div>
      <Disclaimer />
    </div>
  );
}

function Header({
  data,
  onRefresh,
  refreshing,
}: {
  data: HealthReport;
  onRefresh: () => void;
  refreshing: boolean;
}) {
  return (
    <div className="flex items-start justify-between gap-4 rounded-2xl border border-slate-200 bg-gradient-to-br from-white to-slate-50 p-6 shadow-card dark:border-slate-800 dark:from-slate-900 dark:to-slate-950">
      <div>
        <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
          Veri Sağlığı
        </h1>
        <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
          Oluşturma: {trDateTime(data.generated_at)} · Skor evreni:{" "}
          {data.scoring_universe_n} hisse
        </p>
        <p className="mt-1 text-xs text-slate-400 dark:text-slate-500">
          Genel durum = en kötü girdi kaynağı. Çıktı bayatlığı genel durumu en fazla
          “Dikkat”e çeker, “Sorun” yapmaz. Tüm okumalar salt-okunur.
        </p>
      </div>
      <button
        type="button"
        onClick={onRefresh}
        disabled={refreshing}
        className="inline-flex shrink-0 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-600 transition-colors hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800"
      >
        <RefreshCw className={`h-4 w-4 ${refreshing ? "animate-spin" : ""}`} />
        Yenile
      </button>
    </div>
  );
}

function Overall({ data }: { data: HealthReport }) {
  const m = healthMeta(data.overall);
  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-center gap-6">
        <div className={`flex flex-col items-center justify-center rounded-xl border px-6 py-4 ${m.chip}`}>
          <span className={`mb-1 h-3 w-3 rounded-full ${m.dot}`} />
          <span className="text-lg font-bold uppercase tracking-wide">{m.tr}</span>
        </div>
        <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
          <CountPill status="green" n={data.counts.green} label="Sağlıklı" />
          <CountPill status="amber" n={data.counts.amber} label="Dikkat" />
          <CountPill status="red" n={data.counts.red} label="Sorun" />
          {data.counts.skipped ? (
            <CountPill status="skipped" n={data.counts.skipped} label="Uygulanmaz" />
          ) : null}
          {data.counts.unknown ? (
            <CountPill status="unknown" n={data.counts.unknown} label="Bilinmiyor" />
          ) : null}
        </div>
      </div>
    </Card>
  );
}

function CountPill({ status, n, label }: { status: string; n: number; label: string }) {
  return (
    <span className="inline-flex items-center gap-2 font-medium text-slate-600 dark:text-slate-300">
      <StatusDot status={status} />
      {label}: <span className="font-mono tabular-nums">{n}</span>
    </span>
  );
}

function ManifestPanel({ groups }: { groups: ManifestGroup[] }) {
  const [open, setOpen] = useState(false);
  return (
    <Card>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between gap-3 px-5 py-4 text-left"
      >
        <span className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
          <Database className="h-4 w-4" />
          Sağlanan Veri (manifesto)
        </span>
        <ChevronDown
          className={`h-4 w-4 text-slate-400 transition-transform ${open ? "rotate-180" : ""}`}
        />
      </button>
      {open ? (
        <div className="space-y-5 border-t border-slate-100 px-5 py-4 dark:border-slate-800">
          {groups.map((g) => (
            <div key={g.group_tr}>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                {g.group_tr}
              </h3>
              <ul className="space-y-2">
                {g.sources.map((s) => (
                  <li key={s.collection} className="grid grid-cols-1 gap-1 sm:grid-cols-[14rem_1fr]">
                    <div className="flex items-baseline gap-2">
                      <span className="font-medium text-slate-700 dark:text-slate-200">
                        {s.name_tr}
                      </span>
                      <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-500 dark:bg-slate-800 dark:text-slate-400">
                        {s.collection}
                      </code>
                    </div>
                    <div className="text-sm text-slate-500 dark:text-slate-400">
                      {s.desc_tr}
                      {s.feeds_tr.length ? (
                        <span className="text-slate-400 dark:text-slate-500">
                          {" "}
                          → {s.feeds_tr.join(", ")}
                        </span>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      ) : null}
    </Card>
  );
}

function SourceCard({ src }: { src: SourceHealth }) {
  const [open, setOpen] = useState(false);
  const m = healthMeta(src.status);
  return (
    <Card className="flex flex-col">
      <div className={`flex items-start justify-between gap-3 rounded-t-2xl border-b px-4 py-3 ${m.chip}`}>
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <StatusDot status={src.status} />
            <span className="truncate font-semibold">{src.name_tr}</span>
          </div>
          <div className="mt-0.5 flex items-center gap-1.5 text-xs opacity-80">
            <code className="font-mono">{src.collections.join(", ")}</code>
            <span>·</span>
            <span>{roleLabel(src.role)}</span>
          </div>
        </div>
        <StatusChip status={src.status} />
      </div>

      <div className="space-y-2 px-4 py-3 text-sm">
        <Row label="Son güncelleme" value={trDate(src.last_updated)} />
        <Row
          label="Kapsam"
          value={
            src.coverage_pct !== null
              ? `${pct(src.coverage_pct, 0)} (${src.present_n}/${src.expected_n})`
              : "—"
          }
        />
        <Row label="Son koşu" value={jobLine(src)} />
        <Row label="Besler" value={feedsLine(src)} />
      </div>

      <div className="flex flex-wrap gap-1.5 px-4 pb-3">
        {src.findings.map((f) => (
          <FindingPill key={f.check_id} f={f} />
        ))}
      </div>

      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="mt-auto flex items-center justify-center gap-1 border-t border-slate-100 px-4 py-2 text-xs font-medium text-slate-500 transition-colors hover:bg-slate-50 dark:border-slate-800 dark:text-slate-400 dark:hover:bg-slate-800/60"
      >
        Detay
        <ChevronDown className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>

      {open ? <FindingTable findings={src.findings} /> : null}
    </Card>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <span className="text-slate-400 dark:text-slate-500">{label}</span>
      <span className="text-right font-medium text-slate-700 dark:text-slate-200">{value}</span>
    </div>
  );
}

function jobLine(src: SourceHealth): string {
  if (src.role === "seed") return "—";
  const j = src.last_job;
  if (!j) return "kayıt yok";
  const mark = j.status === "success" ? "✓" : j.status === "error" ? "✗" : "…";
  const when = trDate((j.finished_at ?? j.started_at)?.slice(0, 10) ?? null);
  const rows = j.rows != null ? ` ${j.rows} satır` : "";
  return `${when} ${mark}${rows}`;
}

function feedsLine(src: SourceHealth): string {
  const f = src.feeds.filter((x) => x !== "pipeline" && x !== "seed");
  if (!f.length) return "pipeline / evren";
  if (f.length > 3) return `${f.length} faktör`;
  return f.join(", ");
}

function FindingPill({ f }: { f: Finding }) {
  const m = healthMeta(f.status);
  return (
    <span
      title={f.summary_tr}
      className={`inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-[11px] ${m.chip}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${m.dot}`} />
      {checkLabel(f.check_id)}
    </span>
  );
}

function FindingTable({ findings }: { findings: Finding[] }) {
  return (
    <div className="overflow-x-auto border-t border-slate-100 dark:border-slate-800">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-100 text-left text-[11px] font-semibold uppercase tracking-wide text-slate-400 dark:border-slate-800 dark:text-slate-500">
            <th className="px-4 py-2">Kontrol</th>
            <th className="px-4 py-2">Durum</th>
            <th className="px-4 py-2">Açıklama</th>
            <th className="px-4 py-2 text-right">Ölçüm</th>
          </tr>
        </thead>
        <tbody>
          {findings.map((f) => (
            <tr key={f.check_id} className="border-b border-slate-50 last:border-0 dark:border-slate-800/60">
              <td className="px-4 py-2 text-slate-600 dark:text-slate-300">{checkLabel(f.check_id)}</td>
              <td className="px-4 py-2">
                <span className="inline-flex items-center gap-1.5">
                  <StatusDot status={f.status} />
                  <span className="text-slate-500 dark:text-slate-400">{healthMeta(f.status).tr}</span>
                </span>
              </td>
              <td className="px-4 py-2 text-slate-500 dark:text-slate-400">{f.summary_tr}</td>
              <td className="px-4 py-2 text-right font-mono tabular-nums text-slate-500 dark:text-slate-400">
                {f.metric !== null ? f.metric.toLocaleString("tr-TR") : "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Disclaimer() {
  return (
    <Card className="p-5">
      <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
        Yöntem
      </h2>
      <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-600 dark:text-slate-300">
        <li>
          Her kaynak için varlık, kapsam, tazelik, şema/aralık, PIT damgası ve
          tutarlılığı, çapraz doğrulama ve faktör kapsamı kontrol edilir. Kaynağın
          durumu = kontrollerinin en kötüsü.
        </li>
        <li>
          Eksik faktör (None) bir hata değildir: momentum algoları seçicidir; yalnızca
          veri-bağımlı faktörler için “None oranı − yapısal taban” izlenir.
        </li>
        <li>
          Cron koşu durumu (<code>job_runs</code>) henüz mevcut değilse “Bilinmiyor”
          gösterilir; rapor asla bu yüzden hata vermez.
        </li>
      </ul>
    </Card>
  );
}
