import { useEffect, useRef } from "react";
import {
  createChart,
  ColorType,
  type IChartApi,
  type ISeriesApi,
  type UTCTimestamp,
} from "lightweight-charts";
import type { HistoryPoint } from "../lib/types";
import { chartTheme } from "../lib/chartTheme";
import { useTheme } from "../lib/theme";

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
      height,
      grid: {
        vertLines: { color: t.grid },
        horzLines: { color: t.grid },
      },
      rightPriceScale: { borderColor: t.border },
      timeScale: { borderColor: t.border },
      crosshair: {
        vertLine: { color: t.crosshair, labelBackgroundColor: t.crosshairLabel },
        horzLine: { color: t.crosshair, labelBackgroundColor: t.crosshairLabel },
      },
    });

    const series: ISeriesApi<"Area"> = chart.addAreaSeries({
      lineColor: t.areaLine,
      topColor: t.areaTop,
      bottomColor: t.areaBottom,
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
  }, [data, height, theme]);

  return <div ref={containerRef} className="w-full" />;
}
