import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, ShieldAlert } from "lucide-react";
import { api } from "../lib/api";
import { pct, num } from "../lib/format";
import { algoLabel } from "../lib/features";
import { Card, CardHeader } from "../components/Card";
import { Spinner, ErrorState } from "../components/States";
import type { CalibrationLatest, Metrics } from "../lib/types";

const CAND_TR: Record<string, string> = {
  default: "Varsayılan (literatür)",
  free: "Serbest optimizasyon",
  robust: "Kısıtlı + tutarlılık",
  "robust_shrunk_0.5": "Kısıtlı + prior'a çekme",
};

export default function ValidationPage() {
  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["calibration"],
    queryFn: api.calibrationLatest,
  });

  if (isLoading) return <Spinner label="Kalibrasyon yükleniyor…" />;
  if (isError || !data)
    return <ErrorState error={error} label="Kalibrasyon raporu yüklenemedi" />;

  return (
    <div className="space-y-6">
      <Header data={data} />
      <DecisionBanner data={data} />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader title="Aday Ağırlıklar — OOS Karşılaştırma" subtitle="TRAIN (in-sample) vs TEST (out-of-sample)" />
          <CandidateTable data={data} />
        </Card>
        <Card>
          <CardHeader title="Walk-Forward Foldları" subtitle="Her fold: bir önceki dönemde optimize, sonraki görülmemiş dönemde test" />
          <WalkForwardTable data={data} />
        </Card>
      </div>
      <Card>
        <CardHeader title="Ağırlık Vektörleri" subtitle="Varsayılan vs aday optimizasyonlar" />
        <WeightsTable data={data} />
      </Card>
      <Note data={data} />
    </div>
  );
}

function Header({ data }: { data: CalibrationLatest }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-gradient-to-br from-white to-slate-50 p-6 shadow-card dark:border-slate-800 dark:from-slate-900 dark:to-slate-950">
      <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
        Ağırlık Kalibrasyonu &amp; Validasyon
      </h1>
      <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
        {data.n_frames} aylık gözlem · Tüm dönem {data.full_period} · Train{" "}
        {data.train_period} · Test {data.test_period}
      </p>
      <p className="mt-1 text-xs text-slate-400 dark:text-slate-500">
        Yöntem: aday ağırlıklar TRAIN'de optimize edilir, görülmemiş TEST'te
        doğrulanır. Default ancak out-of-sample açıkça yenilirse değiştirilir.
      </p>
    </div>
  );
}

function DecisionBanner({ data }: { data: CalibrationLatest }) {
  const adopt = data.decision.adopt_calibrated;
  const tone = adopt
    ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300"
    : "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300";
  const Icon = adopt ? CheckCircle2 : ShieldAlert;
  return (
    <div className={`flex items-start gap-3 rounded-xl border p-4 ${tone}`}>
      <Icon className="mt-0.5 h-5 w-5 shrink-0" />
      <div>
        <div className="font-semibold">
          Karar: {adopt ? `Kalibre ağırlıklar benimsendi (${data.decision.chosen})` : "Varsayılan ağırlıklar korundu"}
        </div>
        <div className="mt-0.5 text-sm opacity-90">{data.decision.rationale}</div>
      </div>
    </div>
  );
}

function cell(m: Metrics | undefined) {
  if (!m)
    return (
      <td className="px-4 py-2.5 text-right text-slate-300 dark:text-slate-600">
        —
      </td>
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
                  {chosen ? <span className="ml-2 rounded-full bg-emerald-600 px-2 py-0.5 text-[10px] font-semibold uppercase text-white dark:bg-emerald-500">seçildi</span> : null}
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
              <tr key={f.fold} className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60 dark:border-slate-800/60 dark:hover:bg-slate-800/40">
                <td className="px-4 py-2.5 text-slate-600 dark:text-slate-300">#{f.fold}</td>
                <td className="px-4 py-2.5 font-mono text-xs text-slate-500 dark:text-slate-400">{f.test_period}</td>
                <td className="px-4 py-2.5 text-right font-mono tabular-nums text-slate-700 dark:text-slate-200">{num(f.default_test.sharpe)}</td>
                <td className={`px-4 py-2.5 text-right font-mono font-semibold tabular-nums ${win ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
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
              <th key={c} className="px-4 py-2.5 text-right">{CAND_TR[c] ?? c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {algos.map((a) => (
            <tr key={a} className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60 dark:border-slate-800/60 dark:hover:bg-slate-800/40">
              <td className="px-4 py-2.5 text-slate-600 dark:text-slate-300">{algoLabel(a)}</td>
              {cands.map((c) => (
                <td key={c} className="px-4 py-2.5 text-right font-mono tabular-nums text-slate-700 dark:text-slate-200">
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

function Note({ data }: { data: CalibrationLatest }) {
  return (
    <Card className="p-5">
      <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Yorum</h2>
      <ul className="list-disc space-y-1.5 pl-5 text-sm text-slate-600 dark:text-slate-300">
        <li>
          <b>Serbest optimizasyon overfit eder:</b> TRAIN'de çarpıcı görünür ama
          görülmemiş TEST'te varsayılanın altında kalır. Bu yüzden in-sample sonuca
          göre ağırlık değiştirmiyoruz.
        </li>
        <li>
          <b>İstatistiksel güç düşük:</b> yalnızca {data.n_frames} aylık gözlemle 8
          ağırlık kalibre etmek zayıftır; literatür priorı baskın kalır.
        </li>
        <li>
          <b>Kanıt-temelli karar:</b> kalibre ağırlık ancak out-of-sample'da açık
          marjla kazanırsa benimsenir. Şu an varsayılanlar robust kabul edildi.
        </li>
        <li>
          Daha uzun geçmiş, banka/sigorta verisi ve daha sık rebalans gözlem
          sayısını artırarak ileride anlamlı kalibrasyona imkan verebilir.
        </li>
      </ul>
    </Card>
  );
}
