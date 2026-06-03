import { createChart, AreaSeries, LineSeries, ColorType } from 'lightweight-charts'
import { useEffect, useRef } from 'react'

import { getChartColors } from '@/lib/chartColors'

type Point = { date: string; strategy: number; benchmark: number }

/** Backtest equity curve — strategy (filled area) vs BIST100 (thin line).
 *  Token-driven colors, solid lines (no dotted). */
export function EquityChart({ data }: { data: Point[] }) {
  const containerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<ReturnType<typeof createChart> | null>(null)

  useEffect(() => {
    if (!containerRef.current) return
    const colors = getChartColors()
    const chart = createChart(containerRef.current, {
      width: containerRef.current.clientWidth || 600,
      height: 300,
      autoSize: false,
      layout: {
        background: { type: ColorType.Solid, color: colors.background },
        textColor: colors.muted,
        fontFamily: 'SF Mono, JetBrains Mono, monospace',
        fontSize: 10,
      },
      grid: {
        vertLines: { color: colors.grid, visible: false },
        horzLines: { color: colors.grid },
      },
      timeScale: { borderColor: colors.grid, timeVisible: false },
      rightPriceScale: { borderColor: colors.grid },
      crosshair: { mode: 0 },
    })
    chartRef.current = chart

    const strat = chart.addSeries(AreaSeries, {
      lineColor: colors.up,
      topColor: colors.up.replace(')', ' / 0.16)'),
      bottomColor: colors.up.replace(')', ' / 0.01)'),
      lineWidth: 2,
      priceLineVisible: false,
    })
    const bench = chart.addSeries(LineSeries, {
      color: colors.muted,
      lineWidth: 1,
      priceLineVisible: false,
      lineStyle: 0,
    })

    const toTime = (d: string) => Math.floor(new Date(d).getTime() / 1000)
    strat.setData(data.map((p) => ({ time: toTime(p.date), value: p.strategy })) as never)
    bench.setData(data.map((p) => ({ time: toTime(p.date), value: p.benchmark })) as never)
    chart.timeScale().fitContent()

    const obs = new ResizeObserver((entries) => {
      for (const e of entries) {
        const w = Math.floor(e.contentRect.width)
        if (w > 0) chartRef.current?.applyOptions({ width: w })
      }
    })
    obs.observe(containerRef.current)
    return () => {
      obs.disconnect()
      chart.remove()
      chartRef.current = null
    }
  }, [data])

  return <div ref={containerRef} className="w-full" />
}
