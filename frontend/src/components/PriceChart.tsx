import { useEffect, useRef } from "react";
import {
  createChart,
  ColorType,
  type IChartApi,
  type ISeriesApi,
  type UTCTimestamp,
} from "lightweight-charts";
import type { HistoryPoint } from "../lib/types";

function toTime(date: string): UTCTimestamp {
  return (Date.parse(date) / 1000) as UTCTimestamp;
}

export function PriceChart({
  data,
  height = 380,
}: {
  data: HistoryPoint[];
  height?: number;
}) {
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
      height,
      grid: {
        vertLines: { color: "#f1f5f9" },
        horzLines: { color: "#f1f5f9" },
      },
      rightPriceScale: { borderColor: "#e2e8f0" },
      timeScale: { borderColor: "#e2e8f0" },
      crosshair: {
        vertLine: { color: "#94a3b8", labelBackgroundColor: "#0f172a" },
        horzLine: { color: "#94a3b8", labelBackgroundColor: "#0f172a" },
      },
    });

    const series: ISeriesApi<"Area"> = chart.addAreaSeries({
      lineColor: "#0ea5e9",
      topColor: "rgba(14, 165, 233, 0.22)",
      bottomColor: "rgba(14, 165, 233, 0.02)",
      lineWidth: 2,
      priceLineVisible: false,
    });

    series.setData(
      data.map((d) => ({ time: toTime(d.date), value: d.close })),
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
  }, [data, height]);

  return <div ref={containerRef} className="w-full" />;
}
