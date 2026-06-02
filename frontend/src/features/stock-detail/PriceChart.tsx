import {
  createChart,
  CandlestickSeries,
  HistogramSeries,
  ColorType,
  type ISeriesApi,
  type IPriceLine,
} from 'lightweight-charts'
import { useEffect, useMemo, useRef, useState } from 'react'

import { useStockHistory } from '@/hooks/useStockDetail'
import { useStockSignal } from '@/hooks/useStockDetail'
import { getChartColors } from '@/lib/chartColors'
import { cn } from '@/lib/format'

type Bar = { time: number; open: number; high: number; low: number; close: number }
type VolumeBar = { time: number; value: number; color: string }

const TIME_RANGES: Array<{ key: string; label: string; days: number }> = [
  { key: '30d', label: '30g', days: 30 },
  { key: '90d', label: '90g', days: 90 },
  { key: '180d', label: '180g', days: 180 },
  { key: '365d', label: '1Y', days: 365 },
]

export default function PriceChart({ symbol }: { symbol: string }) {
  const [rangeKey, setRangeKey] = useState<string>('180d')
  const range = useMemo(
    () => TIME_RANGES.find((r) => r.key === rangeKey) ?? TIME_RANGES[2],
    [rangeKey],
  )
  const { data, isLoading, isError } = useStockHistory(symbol, range.days)
  const { data: signal } = useStockSignal(symbol)

  const containerRef = useRef<HTMLDivElement>(null)
  const volumeContainerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<ReturnType<typeof createChart> | null>(null)
  const volumeChartRef = useRef<ReturnType<typeof createChart> | null>(null)
  const seriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null)
  const volumeSeriesRef = useRef<ISeriesApi<'Histogram'> | null>(null)

  // Stop / take-profit / 52W-high price lines re-applied whenever signal
  // or the candle series changes.
  const stopLineRef = useRef<IPriceLine | null>(null)
  const tpLineRef = useRef<IPriceLine | null>(null)
  const high52wLineRef = useRef<IPriceLine | null>(null)

  // ─── price chart init ────────────────────────────────────────────────
  useEffect(() => {
    if (!containerRef.current) return

    const initialWidth = containerRef.current.clientWidth || 600
    const colors = getChartColors()
    const chart = createChart(containerRef.current, {
      width: initialWidth,
      height: 320,
      autoSize: false,
      layout: {
        background: { type: ColorType.Solid, color: colors.background },
        textColor: colors.foreground,
        fontFamily: 'SF Mono, JetBrains Mono, monospace',
      },
      grid: {
        vertLines: { color: colors.grid },
        horzLines: { color: colors.grid },
      },
      timeScale: {
        borderColor: colors.grid,
        timeVisible: true,
      },
      rightPriceScale: {
        borderColor: colors.grid,
      },
    })
    chartRef.current = chart

    const series = chart.addSeries(CandlestickSeries, {
      upColor: colors.up,
      downColor: colors.down,
      borderVisible: false,
      wickUpColor: colors.up,
      wickDownColor: colors.down,
    })
    seriesRef.current = series

    const observer = new ResizeObserver((entries) => {
      if (!chartRef.current) return
      for (const entry of entries) {
        const width = Math.floor(entry.contentRect.width)
        if (width > 0) chartRef.current.applyOptions({ width })
      }
    })
    observer.observe(containerRef.current)

    return () => {
      observer.disconnect()
      chart.remove()
      chartRef.current = null
      seriesRef.current = null
      stopLineRef.current = null
      tpLineRef.current = null
      high52wLineRef.current = null
    }
  }, [])

  // ─── volume chart init (separate, sync'd time scale) ─────────────────
  useEffect(() => {
    if (!volumeContainerRef.current) return

    const initialWidth = volumeContainerRef.current.clientWidth || 600
    const colors = getChartColors()
    const volumeChart = createChart(volumeContainerRef.current, {
      width: initialWidth,
      height: 90,
      autoSize: false,
      layout: {
        background: { type: ColorType.Solid, color: colors.background },
        textColor: colors.muted,
        fontFamily: 'SF Mono, JetBrains Mono, monospace',
        fontSize: 10,
      },
      grid: {
        vertLines: { color: colors.grid, visible: false },
        horzLines: { color: colors.grid, visible: false },
      },
      timeScale: {
        borderColor: colors.grid,
        timeVisible: false,
        visible: false,
      },
      rightPriceScale: {
        borderColor: colors.grid,
        scaleMargins: { top: 0.1, bottom: 0 },
      },
    })
    volumeChartRef.current = volumeChart

    const volSeries = volumeChart.addSeries(HistogramSeries, {
      priceFormat: { type: 'volume' },
      priceScaleId: '',
    })
    volSeries.priceScale().applyOptions({
      scaleMargins: { top: 0.1, bottom: 0 },
    })
    volumeSeriesRef.current = volSeries

    const observer = new ResizeObserver((entries) => {
      if (!volumeChartRef.current) return
      for (const entry of entries) {
        const width = Math.floor(entry.contentRect.width)
        if (width > 0) volumeChartRef.current.applyOptions({ width })
      }
    })
    observer.observe(volumeContainerRef.current)

    return () => {
      observer.disconnect()
      volumeChart.remove()
      volumeChartRef.current = null
      volumeSeriesRef.current = null
    }
  }, [])

  // ─── apply data ──────────────────────────────────────────────────────
  useEffect(() => {
    if (!data?.bars) return
    if (!seriesRef.current || !volumeSeriesRef.current) return

    if (data.bars.length === 0) {
      seriesRef.current.setData([])
      volumeSeriesRef.current.setData([])
      return
    }

    const colors = getChartColors()
    const candles: Bar[] = data.bars.map((b) => ({
      time: Math.floor(new Date(b.ts).getTime() / 1000),
      open: b.open,
      high: b.high,
      low: b.low,
      close: b.close,
    }))
    const volumes: VolumeBar[] = data.bars.map((b) => ({
      time: Math.floor(new Date(b.ts).getTime() / 1000),
      value: b.volume,
      color: b.close >= b.open ? `${colors.up}66` : `${colors.down}66`,
    }))

    seriesRef.current.setData(candles as never)
    volumeSeriesRef.current.setData(volumes as never)
    chartRef.current?.timeScale().fitContent()
    volumeChartRef.current?.timeScale().fitContent()
  }, [data])

  // Sync time scale ranges between price + volume so panning/zooming
  // works as a unified chart even though they're two separate instances.
  useEffect(() => {
    const priceChart = chartRef.current
    const volumeChart = volumeChartRef.current
    if (!priceChart || !volumeChart) return

    const handler = (range: { from: number; to: number } | null) => {
      if (range) volumeChart.timeScale().setVisibleLogicalRange(range)
    }
    priceChart.timeScale().subscribeVisibleLogicalRangeChange(handler)
    return () => {
      priceChart.timeScale().unsubscribeVisibleLogicalRangeChange(handler)
    }
  }, [])

  // ─── stop / take-profit / 52W high price lines ───────────────────────
  useEffect(() => {
    const series = seriesRef.current
    if (!series) return

    // Clear existing
    if (stopLineRef.current) {
      series.removePriceLine(stopLineRef.current)
      stopLineRef.current = null
    }
    if (tpLineRef.current) {
      series.removePriceLine(tpLineRef.current)
      tpLineRef.current = null
    }
    if (high52wLineRef.current) {
      series.removePriceLine(high52wLineRef.current)
      high52wLineRef.current = null
    }

    if (!signal) return

    const colors = getChartColors()
    if (signal.stop_loss != null) {
      stopLineRef.current = series.createPriceLine({
        price: signal.stop_loss,
        color: colors.down,
        lineWidth: 1,
        lineStyle: 2,
        axisLabelVisible: true,
        title: 'stop',
      })
    }
    if (signal.take_profit != null) {
      tpLineRef.current = series.createPriceLine({
        price: signal.take_profit,
        color: colors.up,
        lineWidth: 1,
        lineStyle: 2,
        axisLabelVisible: true,
        title: 'hedef',
      })
    }
    // 52W high marker — derive from features if available
    const features = (signal.features ?? {}) as Record<string, number | undefined>
    const prox = features.proximity_52w
    if (prox !== undefined && prox > 0 && signal.last_price > 0) {
      const high52w = signal.last_price / (prox / 100)
      if (Number.isFinite(high52w) && high52w > signal.last_price * 0.5) {
        high52wLineRef.current = series.createPriceLine({
          price: high52w,
          color: colors.muted,
          lineWidth: 1,
          lineStyle: 1,
          axisLabelVisible: true,
          title: '52W↑',
        })
      }
    }
  }, [signal, data])

  const showEmpty = data && data.bars.length === 0
  const showOverlay = isLoading || isError || showEmpty

  return (
    <div className="rounded-lg border border-border bg-card p-3">
      <div className="mb-2 flex items-center justify-between gap-2">
        <h3 className="font-mono text-xs uppercase tracking-widest text-muted-foreground">
          {symbol} · son {range.label}
        </h3>
        <div className="flex items-center gap-1 font-mono text-[10px]">
          {TIME_RANGES.map((r) => (
            <button
              key={r.key}
              onClick={() => setRangeKey(r.key)}
              className={cn(
                'rounded border px-1.5 py-0.5 uppercase tracking-widest transition-colors',
                r.key === rangeKey
                  ? 'border-accent bg-accent/15 text-accent'
                  : 'border-border text-muted-foreground hover:border-accent/40 hover:text-foreground',
              )}
            >
              {r.label}
            </button>
          ))}
        </div>
      </div>

      <div className="relative" style={{ minHeight: 320 }}>
        <div ref={containerRef} style={{ width: '100%', height: 320 }} />
        {showOverlay && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center font-mono text-xs">
            {isLoading && <span className="text-muted-foreground">grafik yükleniyor…</span>}
            {isError && <span className="text-neg-soft">Veri yüklenemedi.</span>}
            {showEmpty && (
              <span className="text-muted-foreground">
                Bu sembol için fiyat verisi yok. Bootstrap çalıştırın.
              </span>
            )}
          </div>
        )}
      </div>

      {/* VOLUME PANEL — sync'd time scale */}
      <div className="mt-1 flex items-baseline justify-between border-t border-border/30 pt-1">
        <span className="font-mono text-[9px] uppercase tracking-widest text-muted-foreground">
          hacim
        </span>
      </div>
      <div ref={volumeContainerRef} style={{ width: '100%', height: 90 }} />
    </div>
  )
}
