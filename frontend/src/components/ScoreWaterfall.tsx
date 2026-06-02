import { num, score } from "../lib/format";
import { algoLabel, isDiagnosticRelevant } from "../lib/features";
import { algoDesc, algoVerdict, diagNote } from "../lib/descriptions";
import { vetoInfo, vetoBadgeClass } from "../lib/vetos";
import { InfoTip } from "./InfoTip";
import type { AlgorithmRow, Signal } from "../lib/types";

function bandFill(s: number): string {
  if (s >= 60) return "bg-emerald-200 dark:bg-emerald-500/30";
  if (s >= 45) return "bg-green-200 dark:bg-green-500/30";
  if (s >= 30) return "bg-amber-200 dark:bg-amber-500/30";
  return "bg-rose-200 dark:bg-rose-500/30";
}
function bandText(s: number): string {
  if (s >= 60) return "text-emerald-800 dark:text-emerald-200";
  if (s >= 45) return "text-green-800 dark:text-green-200";
  if (s >= 30) return "text-amber-800 dark:text-amber-200";
  return "text-rose-800 dark:text-rose-200";
}
function verdictClass(s: number | null): string {
  if (s == null) return "italic text-slate-400 dark:text-slate-500";
  if (s >= 50) return "text-emerald-600 dark:text-emerald-400";
  if (s <= 35) return "text-rose-600 dark:text-rose-400";
  return "text-slate-500 dark:text-slate-400";
}
function dotClass(s: number | null): string {
  if (s == null) return "bg-slate-300";
  if (s >= 60) return "bg-emerald-500";
  if (s >= 30) return "bg-amber-500";
  return "bg-rose-500";
}

/** Coverage badge — how many scoring algos actually fired (missing_as_zero context). */
function coverageBadge(fired: number, total: number): { text: string; cls: string } {
  const r = total > 0 ? fired / total : 0;
  if (r >= 0.999)
    return {
      text: "tam destek",
      cls: "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300",
    };
  if (r >= 0.66)
    return {
      text: "geniş destek",
      cls: "border-green-200 bg-green-50 text-green-700 dark:border-green-500/30 dark:bg-green-500/10 dark:text-green-300",
    };
  if (r >= 0.33)
    return {
      text: "kısmi destek",
      cls: "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300",
    };
  return {
    text: "zayıf destek",
    cls: "border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300",
  };
}

function categoryWord(s: number | null): string {
  if (s == null) return "—";
  if (s >= 50) return "Çok güçlü";
  if (s >= 40) return "Güçlü";
  if (s >= 30) return "Nötr";
  return "Zayıf";
}

function actionVerdict(label: string): string {
  switch (label) {
    case "STRONG_BUY":
      return "Güçlü çok-faktör onayı → birincil alım adayı.";
    case "BUY":
      return "Olumlu skor → alım adayı.";
    case "HOLD":
      return "Nötr bölge → izlemede, yeni alım için zayıf.";
    default:
      return "Zayıf skor → kaçınılması önerilir.";
  }
}

/** Production-score waterfall: raw → weighted contribution per scoring algo,
 *  plus the diagnostic (non-scoring) algos. Makes missing_as_zero visible. */
export function ScoreWaterfall({
  signal,
  algorithms,
}: {
  signal: Signal;
  algorithms: AlgorithmRow[];
}) {
  const scoring = algorithms
    .filter((a) => a.role === "scoring")
    .sort((a, b) => b.weight - a.weight);
  // diagnostics shown only when relevant for the stock's sector (#1)
  const diagnostic = algorithms
    .filter((a) => a.role !== "scoring")
    .filter((a) => isDiagnosticRelevant(a.id, signal.sector));

  const fired = scoring.filter((a) => signal.scores[a.id] != null).length;
  const sumWeight = scoring.reduce((acc, a) => acc + a.weight, 0);
  const sumContribution = scoring.reduce(
    (acc, a) => acc + (signal.scores[a.id] != null ? signal.scores[a.id] * a.weight : 0),
    0,
  );
  const rawCombined = sumWeight > 0 ? sumContribution / sumWeight : null;
  const cov = coverageBadge(fired, scoring.length);
  const vetoed = signal.veto_reasons.length > 0;
  const droppedByVeto =
    vetoed && rawCombined != null && rawCombined >= 50 && signal.label !== "STRONG_BUY";

  return (
    <div className="px-5 py-4">
      {/* headline: title + category/verdict + coverage badge */}
      <div className="mb-4 flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 pb-3 dark:border-slate-800">
        <div className="min-w-0">
          <h3 className="text-xs font-semibold uppercase tracking-widest text-slate-500 dark:text-slate-400">
            Üretim Skoru · Waterfall
          </h3>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            <span className={`font-semibold ${verdictClass(signal.combined_score)}`}>
              {categoryWord(signal.combined_score)}
            </span>
            {" · "}
            {actionVerdict(signal.label)}
          </p>
        </div>
        <span
          className={`shrink-0 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${cov.cls}`}
          title={`${fired}/${scoring.length} skorlama algoritması skor üretti. Eksik faktörler missing_as_zero ile paydada kalır (0 katkı) — tek-iki faktörlü hisse skoru şişiremez.`}
        >
          {fired}/{scoring.length} algo · {cov.text}
        </span>
      </div>

      {/* scoring rows */}
      <div className="divide-y divide-slate-50 dark:divide-slate-800">
        {scoring.map((a) => {
          const raw = signal.scores[a.id] ?? null;
          const present = raw != null;
          const contribution = present ? raw * a.weight : 0;
          return (
            <div
              key={a.id}
              className="grid grid-cols-[150px_minmax(0,1fr)] gap-x-4 py-3"
            >
              <div className="self-center">
                <div className="flex items-center gap-1 text-sm font-medium text-slate-700 dark:text-slate-200">
                  <span className="truncate">{algoLabel(a.id)}</span>
                  <InfoTip text={algoDesc(a.id)} />
                </div>
                <div className="font-mono text-xs text-slate-400 dark:text-slate-500">
                  %{num(a.weight * 100, a.weight * 100 < 10 ? 1 : 0)} ağırlık
                </div>
              </div>

              <div className="min-w-0 self-center">
                <div className="relative h-8 overflow-hidden rounded-md bg-slate-100 dark:bg-slate-800">
                  {present ? (
                    <div
                      className={`absolute inset-y-0 left-0 rounded-md ${bandFill(raw)}`}
                      style={{ width: `${Math.max(0, Math.min(100, raw))}%` }}
                    />
                  ) : null}
                  <span
                    className={`absolute inset-0 flex items-center px-3 font-mono text-sm font-semibold ${
                      present ? bandText(raw) : "text-slate-400 dark:text-slate-500"
                    }`}
                  >
                    {present
                      ? `${score(raw)} → +${num(contribution, contribution < 10 ? 1 : 0)}`
                      : "veri yok · gate fail (×0)"}
                  </span>
                </div>
                <p className={`mt-1 text-xs leading-snug ${verdictClass(raw)}`}>
                  → {algoVerdict(a.id, raw)}
                </p>
              </div>
            </div>
          );
        })}
      </div>

      {/* total */}
      <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-3 text-sm dark:border-slate-800">
        <span className="text-slate-500 dark:text-slate-400">Σ ağırlıklı katkı = birleşik skor (ham)</span>
        <span className="font-mono font-semibold tabular-nums text-slate-900 dark:text-slate-100">
          {num(sumContribution, 1)}
        </span>
      </div>
      {vetoed ? (
        <div className="mt-2 space-y-1.5">
          <p className="text-xs text-amber-600 dark:text-amber-400">
            Veto sonrası birleşik skor:{" "}
            <span className="font-mono font-semibold">{score(signal.combined_score)}</span>
            {rawCombined != null ? (
              <span className="text-slate-400 dark:text-slate-500"> (ham {num(rawCombined, 1)})</span>
            ) : null}
          </p>
          <div className="flex flex-wrap gap-1.5">
            {signal.veto_reasons.map((v) => {
              const info = vetoInfo(v);
              return (
                <span
                  key={v}
                  title={info.title}
                  className={`inline-flex cursor-help items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${vetoBadgeClass(info.severity)}`}
                >
                  {info.label}
                </span>
              );
            })}
          </div>
          {droppedByVeto ? (
            <p className="text-[11px] text-slate-400 dark:text-slate-500">
              Ham skor STRONG_BUY eşiğinde ama veto nedeniyle {signal.label} oldu.
            </p>
          ) : null}
        </div>
      ) : null}

      {/* diagnostics */}
      {diagnostic.length ? (
        <div className="mt-5">
          <div className="mb-2 flex items-center gap-2">
            <h3 className="text-xs font-semibold uppercase tracking-widest text-slate-500 dark:text-slate-400">
              Diagnostik
            </h3>
            <span className="text-[10px] font-medium uppercase tracking-wide text-slate-400 dark:text-slate-500">
              combined&apos;a girmez
            </span>
          </div>
          <div className="space-y-2.5">
            {diagnostic.map((a) => {
              const raw = signal.scores[a.id] ?? null;
              return (
                <div key={a.id} className="flex items-center gap-3">
                  <span className={`h-2 w-2 shrink-0 rounded-full ${dotClass(raw)}`} />
                  <span className="flex w-36 shrink-0 items-center gap-1 text-sm text-slate-600 dark:text-slate-300">
                    {algoLabel(a.id)}
                    <InfoTip text={algoDesc(a.id)} />
                  </span>
                  <span className="w-12 shrink-0 font-mono text-sm font-semibold tabular-nums text-slate-700 dark:text-slate-200">
                    {raw != null ? score(raw) : "—"}
                  </span>
                  <span className="min-w-0 flex-1 truncate text-xs text-slate-400 dark:text-slate-500">
                    → {diagNote(a.id, raw)}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      ) : null}
    </div>
  );
}
