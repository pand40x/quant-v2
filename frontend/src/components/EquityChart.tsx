import { useEffect, useRef } from "react";
import {
  createChart,
  ColorType,
  LineStyle,
  type IChartApi,
  type ISeriesApi,
  type UTCTimestamp,
} from "lightweight-charts";
import type { EquityPoint } from "../lib/types";

function toTime(date: string): UTCTimestamp {
  return (Date.parse(date) / 1000) as UTCTimestamp;
}

export function EquityChart({ data }: { data: EquityPoint[] }) {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart: IChartApi = createChart(el, {
      layout: {
        background: { type: ColorType.Solid, color: "#ffffff" },
        textColor: "#475569",
        fontFamily: "Inter, system-ui, sans-serif",
        attributionLogo: false,
      },
      width: el.clientWidth,
      height: 360,
      grid: {
        vertLines: { color: "#f1f5f9" },
        horzLines: { color: "#f1f5f9" },
      },
      rightPriceScale: { borderColor: "#e2e8f0" },
      timeScale: { borderColor: "#e2e8f0", fixLeftEdge: true, fixRightEdge: true },
      crosshair: {
        vertLine: { color: "#94a3b8", labelBackgroundColor: "#0f172a" },
        horzLine: { color: "#94a3b8", labelBackgroundColor: "#0f172a" },
      },
      handleScroll: false,
      handleScale: false,
    });

    const strategy: ISeriesApi<"Line"> = chart.addLineSeries({
      color: "#059669",
      lineWidth: 2,
      priceLineVisible: false,
      lastValueVisible: true,
      title: "Strateji",
    });
    const benchmark: ISeriesApi<"Line"> = chart.addLineSeries({
      color: "#94a3b8",
      lineWidth: 2,
      lineStyle: LineStyle.Solid,
      priceLineVisible: false,
      lastValueVisible: true,
      title: "BIST100",
    });

    strategy.setData(
      data.map((d) => ({ time: toTime(d.date), value: d.strategy })),
    );
    benchmark.setData(
      data.map((d) => ({ time: toTime(d.date), value: d.benchmark })),
    );

    chart.timeScale().fitContent();

    const ro = new ResizeObserver(() => {
      chart.applyOptions({ width: el.clientWidth });
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      chart.remove();
    };
  }, [data]);

  return (
    <div className="relative w-full">
      <div className="mb-3 flex items-center gap-5 px-1 text-xs font-medium text-slate-600">
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-0.5 w-5 rounded bg-emerald-600" />
          Strateji
        </span>
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-0.5 w-5 rounded bg-slate-400" />
          BIST100
        </span>
      </div>
      <div ref={containerRef} className="w-full" />
    </div>
  );
}
