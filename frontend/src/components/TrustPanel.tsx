import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, ChevronRight } from "lucide-react";
import { api } from "../lib/api";
import { pct, num, int } from "../lib/format";
import { algoLabel } from "../lib/features";
import { metricDesc } from "../lib/descriptions";
import { Card, CardHeader } from "./Card";
import { InfoTip } from "./InfoTip";
import type { CalibrationLatest, Metrics } from "../lib/types";

// Adoption double gate (mirror of backend calibration.py: SHARPE_MARGIN, DSR_MIN).
const SHARPE_MARGIN = 0.1;
const DSR_MIN = 0.9;

const CAND_TR: Record<string, string> = {
  default: "Varsayılan (literatür)",
  free: "Serbest optimizasyon",
  robust: "Kısıtlı + tutarlılık",
  "robust_shrunk_0.5": "Kısıtlı + prior'a çekme",
};

/**
 * Plain-language "why can I trust these results?" panel, embedded in the Backtest
 * page. Leads with an everyday-language verdict + analogy; the raw calibration
 * tables (Sharpe / DSR / weight vectors) live in a collapsible "for the curious"
 * section. Self-contained: owns its own query and renders nothing if calibration
 * data is unavailable, so it never breaks the Backtest page.
 */
export function TrustPanel() {
  const { data } = useQuery({
    queryKey: ["calibration"],
    queryFn: api.calibrationLatest,
  });
  if (!data) return null;

  const adopt = data.decision.adopt_calibrated;
  // The "most optimized-looking" candidate = highest in-sample (TRAIN) Sharpe.
  const optName = Object.keys(data.train_metrics)
    .filter((c) => c !== "default")
    .sort(
      (a, b) =>
        (data.train_metrics[b]?.sharpe ?? -Infinity) -
        (data.train_metrics[a]?.sharpe ?? -Infinity),
    )[0];
  const defTr = data.train_metrics.default;
  const defTe = data.test_metrics.default;
  const optTr = optName ? data.train_metrics[optName] : undefined;
  const optTe = optName ? data.test_metrics[optName] : undefined;
  const ds = data.decision.deflated_sharpe;

  return (
    <section className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
          Bu sonuçlara neden güvenebilirim?
        </h2>
        <p className="mt-0.5 text-sm text-slate-500 dark:text-slate-400">
          Stratejinin faktör ağırlıkları “iyi görünsün diye” seçilmedi —
          eğriye-uydurmaya (overfit) karşı test edildi.
        </p>
      </div>

      <div className="flex items-start gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-emerald-900 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-200">
        <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600 dark:text-emerald-400" />
        <div>
          <div className="font-semibold">
            {adopt
              ? "Kalibre ağırlıklar benimsendi — görülmemiş veride de açık marjla kazandı ve şans testini geçti."
              : "Sonuçlar eğriye-uydurma değil — disiplinli, literatür-temelli varsayılan ağırlıklar korundu."}
          </div>
          <div className="mt-1 text-sm opacity-90">
            Ağırlıkları geçmiş veriye göre “optimize” etmeyi denedik. Tıpkı sınav
            sorularını ezberleyen bir öğrenci gibi, optimize ağırlıklar geçmişte
            çarpıcı görünür ama daha önce görmedikleri veride çuvallar. Biz ezberi
            değil, görülmemiş veride de işe yarayanı seçtik.
          </div>
        </div>
      </div>

      {!adopt && optTr && optTe && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <PlainCard
            tone="neutral"
            kicker="1 · Geçmişte (ezberlenen veri)"
            value={num(optTr.sharpe)}
            metricLabel="risk-ayarlı başarı"
            metricInfo={metricDesc("sharpe")}
            note={`Optimize ağırlıklar burada parlıyor — varsayılan yalnızca ${num(defTr.sharpe)}.`}
          />
          <PlainCard
            tone="ok"
            kicker="2 · Yeni, görülmemiş veride"
            value={num(defTe.sharpe)}
            metricLabel="varsayılan kazanıyor"
            note={`Gerçek sınavda üstünlük tersine dönüyor: optimize ${num(optTe.sharpe)}’e düşüyor. Ezber işe yaramadı.`}
          />
          <PlainCard
            tone="warn"
            kicker="3 · Şans kontrolü"
            value={ds ? pct(ds.dsr, 0) : "—"}
            metricLabel={`güven · eşik ${pct(DSR_MIN, 0)}`}
            note={
              ds
                ? `${int(ds.n_trials)} kombinasyon denenince en iyisi bile şansla parlamış olabilir; bu “şanstan arındırılmış” güven ${pct(DSR_MIN, 0)} eşiğini geçemedi.`
                : "Şans payı testi bu koşuda hesaplanmadı."
            }
          />
        </div>
      )}

      <p className="text-sm text-slate-600 dark:text-slate-300">
        <b>Sonuç:</b>{" "}
        {adopt
          ? "Kalibre ağırlıklar her iki kapıyı da geçtiği için benimsendi."
          : "Varsayılan ağırlıklar korundu."}{" "}
        Bir ağırlık ancak görülmemiş veride <b>açık marjla</b> (≥
        {num(SHARPE_MARGIN, 2)} Sharpe) kazanır <b>ve</b> şans testini (Deflated
        Sharpe ≥{pct(DSR_MIN, 0)}) geçerse benimsenir — bu iki kapı, “geçmişe
        mükemmel uyan ama canlıda batan” stratejilere karşı sigortadır.
      </p>

      <details className="group rounded-2xl border border-slate-200 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900">
        <summary className="flex cursor-pointer list-none items-center gap-2 text-sm font-semibold text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-slate-100">
          <ChevronRight className="h-4 w-4 shrink-0 transition-transform group-open:rotate-90" />
          Meraklısına: teknik ayrıntı — Sharpe, DSR/PSR, ağırlık tabloları
        </summary>
        <div className="mt-4 space-y-4">
          <p className="text-xs text-slate-400 dark:text-slate-500">
            {data.n_frames} aylık gözlem · Tüm dönem {data.full_period} · Train{" "}
            {data.train_period} · Test {data.test_period}. Yöntem: aday ağırlıklar
            TRAIN'de optimize edilir, görülmemiş TEST'te doğrulanır.
          </p>
          <GatePanel data={data} />
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            <Card>
              <CardHeader
                title="Aday Ağırlıklar — OOS Karşılaştırma"
                subtitle="TRAIN (in-sample) vs TEST (out-of-sample)"
              />
              <CandidateTable data={data} />
            </Card>
            <Card>
              <CardHeader
                title="Walk-Forward Foldları"
                subtitle="Her fold: bir önceki dönemde optimize, sonraki görülmemiş dönemde test"
              />
              <WalkForwardTable data={data} />
            </Card>
          </div>
          <Card>
            <CardHeader
              title="Ağırlık Vektörleri"
              subtitle="Varsayılan vs aday optimizasyonlar"
            />
            <WeightsTable data={data} />
          </Card>
        </div>
      </details>
    </section>
  );
}

function PlainCard({
  tone,
  kicker,
  value,
  metricLabel,
  metricInfo,
  note,
}: {
  tone: "neutral" | "ok" | "warn";
  kicker: string;
  value: string;
  metricLabel: string;
  metricInfo?: string;
  note: string;
}) {
  const valTone =
    tone === "ok"
      ? "text-emerald-600 dark:text-emerald-400"
      : tone === "warn"
        ? "text-amber-600 dark:text-amber-400"
        : "text-slate-900 dark:text-slate-100";
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-card dark:border-slate-800 dark:bg-slate-900">
      <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400 dark:text-slate-500">
        {kicker}
      </div>
      <div className={`mt-1 font-mono text-3xl font-bold tabular-nums ${valTone}`}>
        {value}
      </div>
      <div className="mt-0.5 inline-flex items-center gap-1 text-xs font-medium text-slate-500 dark:text-slate-400">
        {metricLabel}
        {metricInfo ? <InfoTip text={metricInfo} /> : null}
      </div>
      <p className="mt-2 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
        {note}
      </p>
    </div>
  );
}

function GatePanel({ data }: { data: CalibrationLatest }) {
  const ds = data.decision.deflated_sharpe;
  if (!ds) return null; // older runs predate the H9 DSR/PSR gate
  const dsrPass = ds.dsr >= DSR_MIN;
  const adopt = data.decision.adopt_calibrated;
  return (
    <Card className="p-5">
      <CardHeader
        title="Adopsiyon Kapısı — Deflated Sharpe (H9)"
        subtitle="En iyi aday adayın TEST getirisinde; PSR'yi denenen ağırlık adayı sayısına göre deflate eder (seçim yanlılığı cezası)"
      />
      <div className="mt-1 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label="PSR" value={num(ds.psr, 3)} hint="olasılıksal Sharpe (>0)" />
        <Stat
          label="DSR"
          value={num(ds.dsr, 3)}
          hint={`≥${num(DSR_MIN, 2)} gerek`}
          tone={dsrPass ? "ok" : "warn"}
        />
        <Stat label="Deneme sayısı" value={int(ds.n_trials)} hint="aramanın genişliği" />
        <Stat label="OOS gözlem" value={int(ds.n)} hint="test ay sayısı" />
      </div>
      <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">
        En iyi aday PSR <b>{num(ds.psr, 2)}</b> (tek başına güçlü) olsa da,{" "}
        <b>{int(ds.n_trials)}</b> ağırlık denemesine göre deflate edilince DSR{" "}
        <b>{num(ds.dsr, 2)}</b>
        {dsrPass
          ? ` ≥ ${num(DSR_MIN, 2)} → kapıyı geçer.`
          : ` < ${num(DSR_MIN, 2)} → kapıyı geçemez (binlerce aday denenince yüksek Sharpe şansla da çıkar).`}{" "}
        {adopt
          ? "Çift kapı geçildi → kalibre ağırlıklar benimsendi."
          : "Çift kapının biri kapalı → varsayılan ağırlıklar korundu."}
      </p>
    </Card>
  );
}

function Stat({
  label,
  value,
  hint,
  tone = "neutral",
}: {
  label: string;
  value: string;
  hint?: string;
  tone?: "neutral" | "ok" | "warn";
}) {
  const valTone =
    tone === "ok"
      ? "text-emerald-600 dark:text-emerald-400"
      : tone === "warn"
        ? "text-amber-600 dark:text-amber-400"
        : "text-slate-900 dark:text-slate-100";
  return (
    <div className="rounded-xl border border-slate-100 bg-slate-50/60 p-3 dark:border-slate-800 dark:bg-slate-800/40">
      <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400 dark:text-slate-500">
        {label}
      </div>
      <div className={`mt-0.5 font-mono text-xl font-semibold tabular-nums ${valTone}`}>
        {value}
      </div>
      {hint ? (
        <div className="mt-0.5 text-[11px] text-slate-400 dark:text-slate-500">{hint}</div>
      ) : null}
    </div>
  );
}

function cell(m: Metrics | undefined) {
  if (!m)
    return (
      <td className="px-4 py-2.5 text-right text-slate-300 dark:text-slate-600">—</td>
    );
  return (
    <td className="px-4 py-2.5 text-right font-mono tabular-nums">
      <span className="text-slate-900 dark:text-slate-100">{pct(m.cagr)}</span>
      <span className="text-slate-400 dark:text-slate-500"> / {num(m.sharpe)}</span>
    </td>
  );
}

function CandidateTable({ data }: { data: CalibrationLatest }) {
  const cands = Object.keys(data.test_metrics);
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-100 text-left text-xs font-semibold uppercase tracking-wide text-slate-400 dark:border-slate-800 dark:text-slate-500">
            <th className="px-4 py-2.5">Aday</th>
            <th className="px-4 py-2.5 text-right">TRAIN cagr / sharpe</th>
            <th className="px-4 py-2.5 text-right">TEST cagr / sharpe</th>
          </tr>
        </thead>
        <tbody>
          {cands.map((c) => {
            const chosen = c === data.decision.chosen;
            return (
              <tr
                key={c}
                className={`border-b border-slate-50 last:border-0 dark:border-slate-800/60 ${chosen ? "bg-emerald-50/60 dark:bg-emerald-500/10" : "hover:bg-slate-50/60 dark:hover:bg-slate-800/40"}`}
              >
                <td className="px-4 py-2.5 font-medium text-slate-700 dark:text-slate-200">
                  {CAND_TR[c] ?? c}
                  {chosen ? (
                    <span className="ml-2 rounded-full bg-emerald-600 px-2 py-0.5 text-[10px] font-semibold uppercase text-white dark:bg-emerald-500">
                      seçildi
                    </span>
                  ) : null}
                </td>
                {cell(data.train_metrics[c])}
                {cell(data.test_metrics[c])}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function WalkForwardTable({ data }: { data: CalibrationLatest }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-100 text-left text-xs font-semibold uppercase tracking-wide text-slate-400 dark:border-slate-800 dark:text-slate-500">
            <th className="px-4 py-2.5">Fold</th>
            <th className="px-4 py-2.5">Test dönemi</th>
            <th className="px-4 py-2.5 text-right">Default Sharpe</th>
            <th className="px-4 py-2.5 text-right">Kalibre Sharpe</th>
          </tr>
        </thead>
        <tbody>
          {data.walk_forward.map((f) => {
            const win = f.calibrated_test.sharpe > f.default_test.sharpe;
            return (
              <tr
                key={f.fold}
                className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60 dark:border-slate-800/60 dark:hover:bg-slate-800/40"
              >
                <td className="px-4 py-2.5 text-slate-600 dark:text-slate-300">
                  #{f.fold}
                </td>
                <td className="px-4 py-2.5 font-mono text-xs text-slate-500 dark:text-slate-400">
                  {f.test_period}
                </td>
                <td className="px-4 py-2.5 text-right font-mono tabular-nums text-slate-700 dark:text-slate-200">
                  {num(f.default_test.sharpe)}
                </td>
                <td
                  className={`px-4 py-2.5 text-right font-mono font-semibold tabular-nums ${win ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}
                >
                  {num(f.calibrated_test.sharpe)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function WeightsTable({ data }: { data: CalibrationLatest }) {
  const cands = Object.keys(data.weights);
  const algos = Object.keys(data.weights.default ?? {});
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-100 text-left text-xs font-semibold uppercase tracking-wide text-slate-400 dark:border-slate-800 dark:text-slate-500">
            <th className="px-4 py-2.5">Algoritma</th>
            {cands.map((c) => (
              <th key={c} className="px-4 py-2.5 text-right">
                {CAND_TR[c] ?? c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {algos.map((a) => (
            <tr
              key={a}
              className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60 dark:border-slate-800/60 dark:hover:bg-slate-800/40"
            >
              <td className="px-4 py-2.5 text-slate-600 dark:text-slate-300">
                {algoLabel(a)}
              </td>
              {cands.map((c) => (
                <td
                  key={c}
                  className="px-4 py-2.5 text-right font-mono tabular-nums text-slate-700 dark:text-slate-200"
                >
                  {pct(data.weights[c]?.[a] ?? 0)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
