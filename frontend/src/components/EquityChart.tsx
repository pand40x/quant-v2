import { createChart, AreaSeries, LineSeries, ColorType } from 'lightweight-charts'
import { useEffect, useRef } from 'react'

import { getChartColors } from '@/lib/chartColors'

type Point = { date: string; strategy: number; benchmark: number }
type ChartPoint = { time: number; strategy: number; benchmark: number }

function normalizeChartData(data: Point[]): ChartPoint[] {
  const byTime = new Map<number, ChartPoint>()
  data.forEach((point) => {
    const time = Math.floor(new Date(point.date).getTime() / 1000)
    if (!Number.isFinite(time)) return
    byTime.set(time, {
      time,
      strategy: point.strategy,
      benchmark: point.benchmark,
    })
  })
  return [...byTime.values()].sort((a, b) => a.time - b.time)
}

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

    const chartData = normalizeChartData(data)
    strat.setData(chartData.map((p) => ({ time: p.time, value: p.strategy })) as never)
    bench.setData(chartData.map((p) => ({ time: p.time, value: p.benchmark })) as never)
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
