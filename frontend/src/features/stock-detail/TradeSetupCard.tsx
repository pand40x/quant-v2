/**
 * Trade setup visualization for the stock detail page. Renders a
 * horizontal bar showing the relative position of stop / current price /
 * take-profit, with distance % labels and a computed risk:reward ratio.
 *
 * Mirrors the sidebar's Trade Setup block (in monitor.tsx) but with
 * room for richer presentation since the detail page is full-width.
 */
import type { SignalRow } from '@/lib/api'
import { cn, formatNumber, formatPct } from '@/lib/format'

export default function TradeSetupCard({ signal }: { signal: SignalRow }) {
  const { stop_loss: stop, take_profit: tp, last_price: price } = signal

  if (stop == null && tp == null) return null

  const stopDist = stop != null && price > 0 ? (stop - price) / price : null
  const tpDist = tp != null && price > 0 ? (tp - price) / price : null
  const rr =
    stop != null && tp != null && price > stop
      ? (tp - price) / (price - stop)
      : null

  // Position on the 0..100 bar. Stop is left anchor, hedef right anchor,
  // current price falls somewhere between them. Min/max derived so the
  // bar always shows full extent.
  const min = Math.min(stop ?? price, price, tp ?? price)
  const max = Math.max(stop ?? price, price, tp ?? price)
  const range = max - min
  const pct = (v: number) => (range > 0 ? ((v - min) / range) * 100 : 50)

  return (
    <section className="rounded-lg border border-border bg-card p-4">
      <div className="mb-3 flex items-baseline justify-between">
        <h3 className="font-mono text-xs uppercase tracking-widest text-muted-foreground">
          Trade Setup
        </h3>
        <span
          className="font-mono text-[10px] text-muted-foreground"
          title="Stop = last − 2.5×ATR · take-profit simetrik hedef · R:R = (tp − fiyat) / (fiyat − stop)"
        >
          algo önerisi · 2.5×ATR
        </span>
      </div>

      {/* HORIZONTAL BAR — stop on left, current marker in middle, hedef on right */}
      <div className="relative mt-2 h-3 rounded-full bg-muted/40">
        {/* loss zone (stop → current) */}
        {stop != null && (
          <div
            className="absolute inset-y-0 rounded-l-full bg-neg/30"
            style={{
              left: `${pct(stop)}%`,
              width: `${Math.max(0, pct(price) - pct(stop))}%`,
            }}
          />
        )}
        {/* reward zone (current → tp) */}
        {tp != null && (
          <div
            className="absolute inset-y-0 rounded-r-full bg-pos/30"
            style={{
              left: `${pct(price)}%`,
              width: `${Math.max(0, pct(tp) - pct(price))}%`,
            }}
          />
        )}
        {/* stop marker */}
        {stop != null && (
          <div
            className="absolute inset-y-[-4px] w-0.5 bg-neg"
            style={{ left: `${pct(stop)}%` }}
            title={`Stop ₺${formatNumber(stop, 2)}`}
          />
        )}
        {/* current price marker */}
        <div
          className="absolute inset-y-[-6px] w-1 rounded-full bg-foreground"
          style={{ left: `calc(${pct(price)}% - 2px)` }}
          title={`Mevcut ₺${formatNumber(price, 2)}`}
        />
        {/* tp marker */}
        {tp != null && (
          <div
            className="absolute inset-y-[-4px] w-0.5 bg-pos"
            style={{ left: `${pct(tp)}%` }}
            title={`Hedef ₺${formatNumber(tp, 2)}`}
          />
        )}
      </div>

      {/* LABELS — under the bar */}
      <div className="mt-4 flex items-baseline justify-between font-mono text-[10px]">
        <div className="text-left">
          <div className="text-[9px] uppercase tracking-widest text-neg-soft">stop</div>
          <div className="mt-0.5 font-mono text-sm font-semibold tabular text-neg-soft">
            ₺{stop != null ? formatNumber(stop, 2) : '—'}
          </div>
          {stopDist !== null && (
            <div className="font-mono text-[9px] tabular text-neg-soft">{formatPct(stopDist)}</div>
          )}
        </div>
        <div className="text-center">
          <div className="text-[9px] uppercase tracking-widest text-muted-foreground">mevcut</div>
          <div className="mt-0.5 font-mono text-sm font-semibold tabular text-foreground">
            ₺{formatNumber(price, 2)}
          </div>
          <div className="font-mono text-[9px] uppercase tracking-widest text-muted-foreground">
            son fiyat
          </div>
        </div>
        <div className="text-right">
          <div className="text-[9px] uppercase tracking-widest text-pos">hedef</div>
          <div className="mt-0.5 font-mono text-sm font-semibold tabular text-pos">
            ₺{tp != null ? formatNumber(tp, 2) : '—'}
          </div>
          {tpDist !== null && (
            <div className="font-mono text-[9px] tabular text-pos">{formatPct(tpDist)}</div>
          )}
        </div>
      </div>

      {/* RISK / REWARD + SIZING — bottom grid */}
      <div className="mt-4 grid grid-cols-2 gap-3 border-t border-border/30 pt-3 sm:grid-cols-4">
        <SetupStat
          label="R:R"
          value={rr !== null ? `1 : ${rr.toFixed(2)}` : '—'}
          tone={
            rr === null
              ? 'text-muted-foreground'
              : rr >= 2
                ? 'text-pos'
                : rr >= 1
                  ? 'text-foreground/85'
                  : 'text-neg-soft'
          }
          title="Risk-reward = (hedef − fiyat) / (fiyat − stop). ≥2 ideal, <1 negatif beklenti."
        />
        <SetupStat
          label="Risk %"
          value={stopDist !== null ? formatPct(Math.abs(stopDist), false) : '—'}
          tone="text-neg-soft"
          title="Stop'a kadar pozisyon değer kaybı (kayıp büyüklüğü)"
        />
        <SetupStat
          label="Ödül %"
          value={tpDist !== null ? formatPct(tpDist, false) : '—'}
          tone="text-pos"
          title="Hedefe kadar pozisyon değer kazancı"
        />
        <SetupStat
          label="Pay"
          value={
            signal.suggested_allocation_pct != null && signal.suggested_allocation_pct > 0
              ? formatPct(signal.suggested_allocation_pct, false)
              : '—'
          }
          tone="text-accent"
          title="Picks içi score-ağırlıklı portföy payı (suggested_allocation_pct)"
        />
      </div>

      {signal.exit_reason && (
        <p className="mt-3 font-mono text-[10px] leading-snug text-muted-foreground">
          <span className="text-muted-foreground/90">çıkış sebebi: </span>
          <span className="text-foreground/85">{signal.exit_reason}</span>
        </p>
      )}
    </section>
  )
}

function SetupStat({
  label,
  value,
  tone,
  title,
}: {
  label: string
  value: string
  tone: string
  title: string
}) {
  return (
    <div title={title} className="rounded border border-border/40 bg-background/30 px-2 py-1.5">
      <div className="font-mono text-[9px] uppercase tracking-widest text-muted-foreground">
        {label}
      </div>
      <div className={cn('mt-0.5 font-mono text-sm font-semibold tabular', tone)}>{value}</div>
    </div>
  )
}
