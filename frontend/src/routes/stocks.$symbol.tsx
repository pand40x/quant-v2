import { Link, createFileRoute } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft } from 'lucide-react'
import { fetchStockQuote } from '@/lib/api'

import PriceChart from '@/features/stock-detail/PriceChart'
import ScoreBreakdown from '@/features/stock-detail/ScoreBreakdown'
import TradeSetupCard from '@/features/stock-detail/TradeSetupCard'
import WhySelectedTabs from '@/features/stock-detail/WhySelectedTabs'
import { useStockSignal } from '@/hooks/useStockDetail'
import { MonitorPageShell } from '@/components/MonitorChrome'
import SignalHealthBadge from '@/features/dashboard/SignalHealthBadge'
import { PageHero, type HeroGlowTone } from '@/components/PageHero'
import {
  formatReturnDisplay,
  labelSeverity,
  regimeDescriptor,
  returnTone,
  returnTooltip,
} from '@/lib/monitor-ui'
import { cn, formatNumber, formatPct } from '@/lib/format'
import { trackAndCheckDeteriorating } from '@/lib/health-sticky'
import type { SignalRow } from '@/lib/api'

export const Route = createFileRoute('/stocks/$symbol')({
  component: StockDetailPage,
})

function StockDetailPage() {
  const { symbol } = Route.useParams()
  const { data: signal, isLoading } = useStockSignal(symbol)

  return (
    <MonitorPageShell>
      {/* "← geri" → /monitor, sidebar selection state'i hatırlamıyor ama
          aynı pick'i bulup tıklamak kolay. */}
      <div>
        <Link
          to="/monitor"
          className="inline-flex items-center gap-1 font-mono text-[11px] text-muted-foreground transition-colors hover:text-accent"
        >
          <ArrowLeft size={12} />
          monitor'a dön
        </Link>
      </div>

      {/* SYMBOL HEADER — sembol kimliği + label chip + sektör + rejim +
          fiyat / 1g change + watchlist / position aksiyon butonları. */}
      <SymbolHeader symbol={symbol} signal={signal} />

      {/* MAIN GRID — sol kolonda chart + altında TradeSetupCard (chart
          altı eskiden boştu); sağ kolonda ScoreBreakdown (yüksek). Iki
          kolon eşit dolar. */}
      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="space-y-4">
          <PriceChart symbol={symbol} />
          {signal && <TradeSetupCard signal={signal} />}
        </div>
        {isLoading && (
          <div className="rounded-lg border border-border bg-card p-8 text-center font-mono text-xs text-muted-foreground">
            Sinyal yükleniyor…
          </div>
        )}
        {signal && <ScoreBreakdown signal={signal} />}
      </div>

      {/* WhySelectedTabs — niye seçildi / detaylar / bilanço — içerik
          aynı kalıyor. */}
      {signal && (
        <div className="mt-4">
          <WhySelectedTabs signal={signal} />
        </div>
      )}

      {/* NO-SIGNAL empty state */}
      {!isLoading && !signal && (
        <div className="mt-4 rounded-lg border border-warn/40 bg-warn/10 p-4 font-mono text-xs leading-relaxed text-warn">
          <strong>Sinyal yok:</strong> {symbol} bugünkü taramada algoritma puanı üretmedi.
          Olası sebepler:
          <ul className="ml-4 mt-1 list-disc">
            <li>Sembol BIST evreni içinde değil (BIST100 + curated mid-cap ≈ 320 sembol).</li>
            <li>
              Bugünkü <code className="rounded bg-muted px-1">compute-signals</code> job'ı henüz çalışmadı.
            </li>
            <li>Hissenin yeterli fiyat geçmişi yok (algoritmalar ~14 ay veri gerektirir).</li>
          </ul>
        </div>
      )}
    </MonitorPageShell>
  )
}

/* ───────────────────────────────────────────────────────────────────────────
   SYMBOL HEADER — monitor sidebar header pattern'ini genişletilmiş hale
   getirir. Tek satırda kimlik + karar + bağlam + fiyat + aksiyonlar.
   ─────────────────────────────────────────────────────────────────────────── */

function SymbolHeader({
  symbol,
  signal,
}: {
  symbol: string
  signal: SignalRow | undefined
}) {
  const sev = signal ? labelSeverity(signal.label) : null
  const regimeDesc = signal ? regimeDescriptor(signal.regime) : null
  const showDeterioratingCTA = signal?.health
    ? trackAndCheckDeteriorating(symbol, signal.health.label)
    : false

  // Live(ish) price for the header — intraday quote, falls back to the signal's
  // daily close when the quote endpoint is unavailable.
  const quoteQ = useQuery({
    queryKey: ['quote', symbol],
    queryFn: () => fetchStockQuote(symbol),
    refetchInterval: 60_000,
    staleTime: 30_000,
  })
  const livePrice = quoteQ.data?.price ?? signal?.last_price ?? null
  const liveChange = quoteQ.data?.change_pct ?? signal?.return_1d ?? null
  const isLive = quoteQ.data?.source === 'intraday'

  // Severity → PageHero glow tone
  const glow: HeroGlowTone =
    !signal
      ? 'neutral'
      : signal.label === 'STRONG_BUY' || signal.label === 'BUY'
        ? 'pos'
        : signal.label === 'HOLD'
          ? 'warn'
          : 'neg'

  return (
    <div className="mt-3">
      <PageHero glow={glow} className="shadow-[0_4px_16px_-12px_rgba(0,0,0,0.4)]">
        {/* TOP ROW — symbol + chips (label, sector, regime) + score + actions */}
        <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
          <div className="flex min-w-0 flex-1 items-start gap-2">
            {sev && (
              <span aria-hidden className="mt-1 text-xl leading-none">
                {sev.emoji}
              </span>
            )}
            <div className="min-w-0 flex-1">
              <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-2">
                <h1 className="shrink-0 font-mono text-2xl font-bold tracking-wider text-foreground">
                  {symbol}
                </h1>
                {sev && (
                  <span
                    className={cn(
                      'rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-widest',
                      sev.chip,
                    )}
                  >
                    {sev.tr}
                  </span>
                )}
                {signal?.sector && (
                  <span className="font-mono text-[11px] uppercase tracking-wide text-muted-foreground">
                    {signal.sector}
                  </span>
                )}
                {regimeDesc && (
                  <span
                    className={cn(
                      'rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider',
                      regimeDesc.chip,
                    )}
                    title={regimeDesc.hint}
                  >
                    {regimeDesc.word}
                  </span>
                )}
                {signal?.health && <SignalHealthBadge health={signal.health} />}
                {(signal || quoteQ.data) && (
                  <div className="ml-2 flex items-baseline gap-2 font-mono">
                    <span className="text-lg font-semibold tabular text-foreground">
                      ₺{formatNumber(livePrice, 2)}
                    </span>
                    <span
                      className={cn('text-xs tabular', returnTone(liveChange))}
                      title={returnTooltip(liveChange, isLive ? 'canlı 1g getiri' : '1g getiri')}
                    >
                      {isLive ? 'canlı' : 'bugün'} {formatReturnDisplay(liveChange)}
                    </span>
                  </div>
                )}
              </div>
              {signal?.company_name && (
                <p className="mt-0.5 max-w-[420px] truncate font-mono text-[11px] leading-snug text-muted-foreground">
                  {signal.company_name}
                </p>
              )}
            </div>
          </div>

          <div className="flex items-start gap-4">
            {signal && (
              <div className="text-right leading-none">
                <div className={cn('font-mono text-5xl font-bold tracking-tight tabular', sev?.scoreText)}>
                  {Math.round(signal.combined_score)}
                </div>
                <div className="mt-1 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
                  /100
                </div>
              </div>
            )}
          </div>
        </div>

        {/* DETERIORATING CTA — sticky-3-day doğrulama sonrası gösterilir (red=30+sticky=3, precision %60) */}
        {showDeterioratingCTA && signal?.health && (
          <div className="mt-3 flex items-start gap-3 rounded border border-neg/40 bg-neg/10 px-3 py-2">
            <span className="mt-0.5 text-neg-soft" aria-hidden>⚠</span>
            <div className="min-w-0 font-mono text-xs leading-snug">
              <span className="font-semibold text-neg-soft">Sağlık zayıf</span>
              <span className="ml-1 text-muted-foreground">
                — göreli güç, momentum ve hacim yapısı bozulmuş.
                Pozisyonu kapat ve BIST100 ETF'e park etmeyi düşün.
              </span>
              <span className="ml-1 text-muted-foreground/60 text-[10px]">
                (Skor {typeof signal.health.score === 'number' ? Math.round(signal.health.score) : '—'}/100)
              </span>
            </div>
          </div>
        )}

        {/* STAT STRIP — multi-horizon returns + liquidity + context */}
        {signal && <StatStrip signal={signal} />}
      </PageHero>
    </div>
  )
}

/** Header'ın altındaki yatay stat strip — hisseye ait önemli metriklerin
 * inline grid'i. Returns + liquidity + 52W proximity + PE varsa. */
function StatStrip({ signal }: { signal: SignalRow }) {
  const features = (signal.features ?? {}) as Record<string, number | undefined>
  const advTl = features.avg_volume_tl
  const rvol = features.rvol_5d
  const prox52w = features.proximity_52w
  const rsi = features.rsi
  const atrPct = features.atr_pct
  const earningsYield = features.val_ep

  const fmtCompactTL = (v: number) => {
    if (v >= 1_000_000_000) return `${(v / 1_000_000_000).toFixed(1)}B`
    if (v >= 1_000_000) return `${Math.round(v / 1_000_000)}M`
    if (v >= 1_000) return `${Math.round(v / 1_000)}K`
    return String(Math.round(v))
  }

  return (
    <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 border-t border-border/30 pt-3 sm:grid-cols-4 lg:grid-cols-8">
      <Stat
        label="5g"
        value={signal.return_5d !== null ? formatReturnDisplay(signal.return_5d) : '—'}
        tone={returnTone(signal.return_5d)}
        title={returnTooltip(signal.return_5d, '5g getiri') ?? '5 günlük getiri'}
      />
      <Stat
        label="1ay"
        value={signal.return_1m !== null ? formatReturnDisplay(signal.return_1m) : '—'}
        tone={returnTone(signal.return_1m)}
        title={returnTooltip(signal.return_1m, '1ay getiri') ?? '~22 işlem günlük getiri'}
      />
      <Stat
        label="ADV ₺"
        value={advTl !== undefined ? fmtCompactTL(advTl) : '—'}
        tone={
          advTl !== undefined && advTl >= 50_000_000
            ? 'text-foreground'
            : advTl !== undefined && advTl >= 10_000_000
              ? 'text-foreground/80'
              : 'text-muted-foreground'
        }
        title={
          advTl !== undefined
            ? `Ortalama günlük TL hacmi ≈ ${Math.round(advTl).toLocaleString('tr-TR')} ₺ — trend_leaders gate'i 50M ₺`
            : 'Ortalama günlük hacim verisi yok'
        }
      />
      <Stat
        label="RVOL"
        value={rvol !== undefined ? `${rvol.toFixed(2)}x` : '—'}
        tone={
          rvol === undefined
            ? 'text-muted-foreground'
            : rvol >= 1.5
              ? 'text-pos'
              : rvol >= 1.2
                ? 'text-pos-soft'
                : rvol >= 1.0
                  ? 'text-foreground/80'
                  : 'text-neg-soft'
        }
        title="Relatif hacim (5g / 60g ortalama). 52-hafta skorunda yumuşak bileşendir; hard gate değildir"
      />
      <Stat
        label="52W%"
        value={prox52w !== undefined ? `%${prox52w.toFixed(0)}` : '—'}
        tone={
          prox52w === undefined
            ? 'text-muted-foreground'
            : prox52w >= 95
              ? 'text-pos'
              : prox52w >= 85
                ? 'text-pos-soft'
                : 'text-foreground/80'
        }
        title="52 haftalık zirveye yakınlık — fifty_two_week algo gate'i %90"
      />
      <Stat
        label="RSI"
        value={rsi !== undefined ? rsi.toFixed(0) : '—'}
        tone={
          rsi === undefined
            ? 'text-muted-foreground'
            : rsi > 70
              ? 'text-neg-soft'
              : rsi < 35
                ? 'text-pos-soft'
                : 'text-foreground/80'
        }
        title="Relative Strength Index — >70 aşırı alınmış, <35 aşırı satılmış"
      />
      <Stat
        label="ATR%"
        value={atrPct !== undefined ? `%${atrPct.toFixed(1)}` : '—'}
        tone={
          atrPct === undefined
            ? 'text-muted-foreground'
            : atrPct > 6
              ? 'text-warn'
              : 'text-foreground/80'
        }
        title="ATR / fiyat — >%6 yüksek oynaklık; yüzde-puan cinsinden"
      />
      <Stat
        label="E/P"
        value={earningsYield !== undefined ? formatPct(earningsYield, true, 1) : '—'}
        tone={
          earningsYield === undefined || earningsYield <= 0
            ? 'text-muted-foreground'
            : earningsYield >= 0.10
              ? 'text-pos'
              : earningsYield >= 0.04
                ? 'text-foreground/80'
                : 'text-warn'
        }
        title="Kazanç verimi (net kâr / piyasa değeri); value_composite gözlem faktörü"
      />
    </div>
  )
}

function Stat({ label, value, tone, title }: { label: string; value: string; tone: string; title: string }) {
  return (
    <div title={title}>
      <div className="font-mono text-[9px] uppercase tracking-widest text-muted-foreground">
        {label}
      </div>
      <div className={cn('mt-0.5 font-mono text-sm font-semibold tabular leading-tight', tone)}>
        {value}
      </div>
    </div>
  )
}
