import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, AlertTriangle } from "lucide-react";
import { api } from "../lib/api";
import {
  pct,
  num,
  money,
  score,
  trDate,
  labelMeta,
  regimeMeta,
} from "../lib/format";
import { featureLabel, FEATURE_ORDER } from "../lib/features";
import {
  featureDesc,
  HEALTH_DESC,
  HEALTH_COMPONENT_DESC,
} from "../lib/descriptions";
import { Card, CardHeader } from "../components/Card";
import { LabelChip } from "../components/LabelChip";
import { PriceChart } from "../components/PriceChart";
import { ScoreBar, scoreAccent } from "../components/ScoreBar";
import { ScoreWaterfall } from "../components/ScoreWaterfall";
import { InfoTip } from "../components/InfoTip";
import { ErrorState } from "../components/States";
import { Skeleton } from "../components/Skeleton";
import { vetoInfo } from "../lib/vetos";
import type { Signal } from "../lib/types";

function StockDetailSkeleton({ symbol }: { symbol: string }) {
  return (
    <div className="space-y-6">
      <Skeleton className="h-4 w-28" />
      <Skeleton className="h-28 w-full rounded-2xl" />
      <Skeleton className="h-72 w-full rounded-2xl" />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Skeleton className="h-80 w-full rounded-2xl lg:col-span-2" />
        <Skeleton className="h-80 w-full rounded-2xl" />
      </div>
      <span className="sr-only">{symbol} yükleniyor</span>
    </div>
  );
}

export default function StockDetailPage() {
  const { symbol = "" } = useParams();
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["stock", symbol],
    queryFn: () => api.stockHistory(symbol),
    enabled: !!symbol,
  });
  const { data: algoData } = useQuery({
    queryKey: ["algorithms"],
    queryFn: api.algorithms,
    staleTime: 60 * 60 * 1000,
  });

  if (isLoading) return <StockDetailSkeleton symbol={symbol} />;
  if (isError || !data)
    return (
      <ErrorState
        error={error}
        label={`${symbol} yüklenemedi`}
        onRetry={() => refetch()}
      />
    );

  const s = data.signal;
  const meta = labelMeta(s.label);
  const rm = regimeMeta(s.regime);

  return (
    <div className="space-y-6">
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 transition-colors hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
      >
        <ArrowLeft className="h-4 w-4" />
        Monitöre dön
      </Link>

      <Card className="p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-3">
              <h1 className="font-mono text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
                {data.symbol}
              </h1>
              <LabelChip label={s.label} />
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${rm.banner}`}
              >
                <span className={`h-1.5 w-1.5 rounded-full ${rm.dot}`} />
                {rm.tr}
              </span>
            </div>
            <p className="mt-1.5 text-sm text-slate-500 dark:text-slate-400">
              {s.sector ?? "—"} · {trDate(s.date)}
            </p>
          </div>
          <div className="flex items-end gap-8">
            <div className="text-right">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-400 dark:text-slate-500">
                Son Fiyat
              </div>
              <div className="font-mono text-2xl font-bold tabular-nums text-slate-900 dark:text-slate-100">
                {money(s.last_price)}
              </div>
            </div>
            <div className="text-right">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-400 dark:text-slate-500">
                Skor
              </div>
              <div
                className={`font-mono text-4xl font-bold tabular-nums ${meta.text}`}
              >
                {score(s.combined_score)}
              </div>
            </div>
          </div>
        </div>

        {s.veto_reasons.length ? (
          <div className="mt-4 flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span className="font-medium">Veto:</span>
            {s.veto_reasons.map((v) => vetoInfo(v).label).join(", ")}
          </div>
        ) : null}
      </Card>

      <Card className="p-5">
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
          Fiyat Grafiği
        </h2>
        {data.history.length ? (
          <PriceChart data={data.history} />
        ) : (
          <p className="py-12 text-center text-sm text-slate-400 dark:text-slate-500">
            Fiyat geçmişi bulunamadı.
          </p>
        )}
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          {algoData ? (
            <ScoreWaterfall signal={s} algorithms={algoData.algorithms} />
          ) : (
            <p className="px-5 py-8 text-center text-sm text-slate-400 dark:text-slate-500">
              Skorlar yükleniyor…
            </p>
          )}
        </Card>

        <div className="flex flex-col gap-6">
          <TradeSetup s={s} />
          <HealthCard s={s} />
        </div>
      </div>

      <Card>
        <CardHeader title="Teknik Özellikler" subtitle="Seçili göstergeler" />
        <FeatureGrid features={s.features} />
      </Card>
    </div>
  );
}

function TradeSetup({ s }: { s: Signal }) {
  const entry = s.last_price;
  const stop = s.stop_loss;
  const target = s.take_profit;
  const rr =
    stop != null && target != null && entry > stop
      ? (target - entry) / (entry - stop)
      : null;

  return (
    <Card>
      <CardHeader title="İşlem Kurulumu" />
      <div className="grid grid-cols-2 gap-px overflow-hidden bg-slate-100 dark:bg-slate-800">
        <SetupCell label="Stop Loss" value={money(stop)} valueClass="text-rose-600 dark:text-rose-400" />
        <SetupCell label="Giriş (Son)" value={money(entry)} valueClass="text-slate-900 dark:text-slate-100" />
        <SetupCell
          label="Hedef (TP)"
          value={money(target)}
          valueClass="text-emerald-600 dark:text-emerald-400"
        />
        <SetupCell
          label="Pozisyon %"
          value={pct(s.suggested_position_pct)}
          valueClass="text-slate-900 dark:text-slate-100"
        />
      </div>
      <div className="flex items-center justify-between px-5 py-3 text-sm">
        <span className="text-slate-500 dark:text-slate-400">Risk : Getiri</span>
        <span className="font-mono font-semibold tabular-nums text-slate-900 dark:text-slate-100">
          {rr != null ? `1 : ${num(rr)}` : "—"}
        </span>
      </div>
    </Card>
  );
}

function SetupCell({
  label,
  value,
  valueClass,
}: {
  label: string;
  value: string;
  valueClass: string;
}) {
  return (
    <div className="bg-white px-5 py-3 dark:bg-slate-900">
      <div className="text-xs font-medium text-slate-400 dark:text-slate-500">{label}</div>
      <div className={`mt-0.5 font-mono text-lg font-bold tabular-nums ${valueClass}`}>
        {value}
      </div>
    </div>
  );
}

function HealthCard({ s }: { s: Signal }) {
  const h = s.health;
  if (!h) return null;
  const tone =
    h.label === "green"
      ? "text-emerald-600 dark:text-emerald-400"
      : h.label === "red"
        ? "text-rose-600 dark:text-rose-400"
        : "text-amber-600 dark:text-amber-400";
  const comps: { key: string; label: string; value: number }[] = [
    {
      key: "rel_strength_60d",
      label: "Göreli Güç (60g)",
      value: h.components.rel_strength_60d,
    },
    {
      key: "momentum_20d",
      label: "Momentum (20g)",
      value: h.components.momentum_20d,
    },
    {
      key: "volume_ratio",
      label: "Hacim Oranı",
      value: h.components.volume_ratio,
    },
  ];
  return (
    <Card>
      <CardHeader
        title={
          <span className="flex items-center gap-1.5">
            Sağlık
            <InfoTip text={HEALTH_DESC} />
          </span>
        }
        right={
          <span className={`font-mono text-2xl font-bold tabular-nums ${tone}`}>
            {score(h.score)}
          </span>
        }
      />
      <div className="space-y-3 px-5 py-4">
        <p className="text-xs leading-snug text-slate-400 dark:text-slate-500">{HEALTH_DESC}</p>
        {comps.map((c) => (
          <div key={c.key} className="flex items-center gap-3">
            <div className="flex w-40 shrink-0 items-center gap-1 text-sm text-slate-600 dark:text-slate-300">
              {c.label}
              <InfoTip text={HEALTH_COMPONENT_DESC[c.key] ?? ""} />
            </div>
            <ScoreBar value={c.value} accent={scoreAccent(c.value)} />
            <div className="w-12 shrink-0 text-right font-mono text-sm font-semibold tabular-nums text-slate-700 dark:text-slate-200">
              {score(c.value)}
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}

function FeatureGrid({ features }: { features: Record<string, number> }) {
  const ordered = FEATURE_ORDER.filter((k) => k in features);
  const rest = Object.keys(features).filter(
    (k) => !FEATURE_ORDER.includes(k) && !k.includes("stop") && !k.includes("take_profit"),
  );
  const keys = [...ordered, ...rest];
  if (!keys.length) {
    return (
      <p className="px-5 py-8 text-center text-sm text-slate-400 dark:text-slate-500">
        Özellik verisi yok.
      </p>
    );
  }
  return (
    <div className="grid grid-cols-2 gap-px bg-slate-100 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6 dark:bg-slate-800">
      {keys.map((k) => (
        <div key={k} className="bg-white px-4 py-3 dark:bg-slate-900">
          <div className="flex items-center gap-1 text-xs font-medium text-slate-400 dark:text-slate-500">
            {featureLabel(k)}
            <InfoTip text={featureDesc(k)} />
          </div>
          <div className="mt-0.5 font-mono text-base font-semibold tabular-nums text-slate-800 dark:text-slate-200">
            {num(features[k])}
          </div>
        </div>
      ))}
    </div>
  );
}
