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
import { chartTheme } from "../lib/chartTheme";
import { useTheme } from "../lib/theme";

function toTime(date: string): UTCTimestamp {
  return (Date.parse(date) / 1000) as UTCTimestamp;
}

export function EquityChart({ data }: { data: EquityPoint[] }) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const theme = useTheme();

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const t = chartTheme(theme);

    const chart: IChartApi = createChart(el, {
      layout: {
        background: { type: ColorType.Solid, color: t.background },
        textColor: t.text,
        fontFamily: "Inter, system-ui, sans-serif",
        attributionLogo: false,
      },
      width: el.clientWidth,
      height: 360,
      grid: {
        vertLines: { color: t.grid },
        horzLines: { color: t.grid },
      },
      rightPriceScale: { borderColor: t.border },
      timeScale: { borderColor: t.border, fixLeftEdge: true, fixRightEdge: true },
      crosshair: {
        vertLine: { color: t.crosshair, labelBackgroundColor: t.crosshairLabel },
        horzLine: { color: t.crosshair, labelBackgroundColor: t.crosshairLabel },
      },
      handleScroll: false,
      handleScale: false,
    });

    const strategy: ISeriesApi<"Line"> = chart.addLineSeries({
      color: t.strategyLine,
      lineWidth: 2,
      priceLineVisible: false,
      lastValueVisible: true,
      title: "Strateji",
    });
    const benchmark: ISeriesApi<"Line"> = chart.addLineSeries({
      color: t.benchmarkLine,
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
  }, [data, theme]);

  return (
    <div className="relative w-full">
      <div className="mb-3 flex items-center gap-5 px-1 text-xs font-medium text-slate-600 dark:text-slate-300">
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-0.5 w-5 rounded bg-emerald-600 dark:bg-emerald-400" />
          Strateji
        </span>
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-0.5 w-5 rounded bg-slate-400 dark:bg-slate-500" />
          BIST100
        </span>
      </div>
      <div ref={containerRef} className="w-full" />
    </div>
  );
}
