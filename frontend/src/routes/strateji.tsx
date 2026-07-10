import { createFileRoute, Link } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import {
  Activity,
  AlertTriangle,
  ArrowRightLeft,
  BarChart3,
  BellRing,
  CalendarDays,
  CheckCircle2,
  CircleDashed,
  ClipboardCheck,
  DatabaseZap,
  Gauge,
  ListChecks,
  RadioTower,
  RotateCcw,
  Scale,
  ShieldCheck,
  TrendingUp,
  Wallet,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import type { ReactNode } from 'react'

import {
  fetchMonthlyStrategy,
  fetchQuotes,
  type LiquidityRisk,
  type LiveQuote,
  type MacroRiskLevel,
  type MonthlyStrategyPick,
  type MonthlyStrategyResponse,
  type StopMonitorStatus,
} from '@/lib/api'
import { MonitorPageShell } from '@/components/MonitorChrome'
import { cn, formatNumber, formatPct, formatTryAmount, labelColor, scoreColor } from '@/lib/format'
import { formatBacktestMonthLabel } from '@/lib/backtest-window'
import { buildLiveBasketStats, buildMonthEndQuotes, type LiveBasketStats } from '@/lib/monthly-strategy-stats'

export const Route = createFileRoute('/strateji')({
  component: () => <StrategyPage />,
})

const DEFAULT_CAPITAL = 1_000_000

function weightingLabel(weighting: MonthlyStrategyResponse['weighting']) {
  return weighting === 'inverse_vol' ? 'ters volatilite' : 'eşit ağırlık'
}

function StrategyPage() {
  const [selectedMonth, setSelectedMonth] = useState('')
  const [capital, setCapital] = useState(DEFAULT_CAPITAL)

  const { data, isLoading, isError } = useQuery({
    queryKey: ['monthly-strategy', selectedMonth || 'latest'],
    queryFn: () => fetchMonthlyStrategy(selectedMonth || undefined),
  })

  const symbols = useMemo(() => data?.picks.map((pick) => pick.symbol) ?? [], [data])
  // Live quotes belong to the CURRENT month only. A historical basket closed
  // at its planned next-rebalance t+1 exit — pricing it with today's quotes
  // produced nonsense. Past periods use that exact exit close.
  const isPastMonth = useMemo(() => {
    if (!data?.month) return false
    const now = new Date()
    const ym = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`
    return data.month < ym && data.period_exit_date != null
  }, [data])
  const { data: liveQuotes = {} } = useQuery({
    queryKey: ['monthly-strategy-quotes', symbols.join(',')],
    queryFn: () => fetchQuotes(symbols),
    enabled: symbols.length > 0 && !isPastMonth,
    refetchInterval: 60_000,
  })
  const quotes = useMemo(
    () => (isPastMonth && data ? buildMonthEndQuotes(data.picks) : liveQuotes),
    [isPastMonth, data, liveQuotes],
  )

  const months = data?.available_months ?? []
  const activeMonth = selectedMonth || data?.month || (months.length ? months[months.length - 1] : '')

  return (
    <MonitorPageShell className="max-w-[1500px]">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
            Aylık disiplin · açılış sepeti
          </div>
          <h1 className="mt-1 font-mono text-2xl font-bold tracking-wider text-foreground">
            Strateji Paneli
          </h1>
        </div>

        <MonthPicker months={months} activeMonth={activeMonth} onSelect={setSelectedMonth} />
      </div>

      {isLoading && <div className="mt-5 font-mono text-xs text-muted-foreground">strateji sepeti yükleniyor...</div>}
      {isError && <div className="mt-5 font-mono text-xs text-neg-soft">Aylık strateji sepeti yüklenemedi.</div>}

      {data && (
        <>
          <StrategySummary data={data} />
          <SingleWarning data={data} />
          {isPastMonth && (
            <div className="mt-4 rounded border border-warn/30 bg-warn/5 px-3 py-2 font-mono text-[11px] leading-snug text-warn">
              Geçmiş dönem görünümü — fiyatlar ve stop durumu planlı <strong>t+1
              rebalance çıkışına</strong> göredir{data.period_exit_date ? ` (${data.period_exit_date})` : ''};
              canlı kotasyon bindirilmez. Stop parası çıkışa kadar PPF'te bekletilir.
            </div>
          )}

          <div className="mt-5 grid gap-4 xl:grid-cols-[0.95fr_1.55fr]">
            <ExecutionPanel data={data} />
            <AllocationPanel
              capital={capital}
              setCapital={setCapital}
              data={data}
              quotes={quotes}
            />
          </div>

          <OperationsDashboard data={data} capital={capital} quotes={quotes} pastMonth={isPastMonth} />

          <BasketTable
            capital={capital}
            picks={data.picks}
            quotes={quotes}
            weighting={data.weighting}
            pastMonth={isPastMonth}
          />

          <div className="mt-5 grid gap-4 xl:grid-cols-[1fr_1fr]">
            <DriftPanel data={data} />
            <EvidencePanel data={data} />
          </div>

          <p className="mt-4 font-mono text-[11px] text-muted-foreground">
            Bu ekran model kuralını uygulatır; işlem kararı ve gerçekleşen fiyat sorumluluğu kullanıcıdadır.
          </p>
        </>
      )}
    </MonitorPageShell>
  )
}

function MonthPicker({
  months,
  activeMonth,
  onSelect,
}: {
  months: string[]
  activeMonth: string
  onSelect: (month: string) => void
}) {
  const activeIndex = months.indexOf(activeMonth)
  const atEarliest = activeIndex <= 0
  const atLatest = activeIndex < 0 || activeIndex >= months.length - 1
  const optionMonths = months.length ? months : activeMonth ? [activeMonth] : []

  return (
    <div className="flex flex-wrap items-center gap-2">
      <button
        type="button"
        className="rounded-md border border-border bg-card px-2.5 py-2 font-mono text-xs text-muted-foreground transition-colors hover:bg-muted disabled:opacity-40"
        onClick={() => !atEarliest && onSelect(months[activeIndex - 1])}
        disabled={atEarliest}
        title="Önceki ay"
        aria-label="Önceki ay"
      >
        ←
      </button>
      <label className="flex items-center gap-2 rounded-md border border-border bg-card px-3 py-2">
        <CalendarDays size={14} className="text-muted-foreground" />
        <select
          className="bg-transparent font-mono text-xs text-foreground outline-none disabled:opacity-60"
          value={activeMonth}
          onChange={(event) => onSelect(event.target.value)}
          aria-label="Ay seç"
          disabled={optionMonths.length === 0}
        >
          {optionMonths.length === 0 && <option value="">—</option>}
          {[...optionMonths].reverse().map((ym) => (
            <option key={ym} value={ym}>
              {formatBacktestMonthLabel(`${ym}-01`)}
            </option>
          ))}
        </select>
      </label>
      <button
        type="button"
        className="rounded-md border border-border bg-card px-2.5 py-2 font-mono text-xs text-muted-foreground transition-colors hover:bg-muted disabled:opacity-40"
        onClick={() => !atLatest && onSelect(months[activeIndex + 1])}
        disabled={atLatest}
        title="Sonraki ay"
        aria-label="Sonraki ay"
      >
        →
      </button>
      {!atLatest && months.length > 0 && (
        <button
          type="button"
          onClick={() => onSelect('')}
          className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-border bg-card text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          title="Son strateji ayına dön"
          aria-label="Son strateji ayına dön"
        >
          <RotateCcw size={14} />
        </button>
      )}
    </div>
  )
}

function StrategySummary({ data }: { data: MonthlyStrategyResponse }) {
  return (
    <div className="mt-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
      <MetricTile
        icon={<CalendarDays size={15} />}
        label="Açılış"
        value={data.snapshot_date ?? '—'}
        sub={`${data.month} · ${data.rebalance_time}`}
        tone={data.opening_snapshot_available ? 'text-pos' : 'text-warn'}
      />
      <MetricTile
        icon={<Scale size={15} />}
        label="Sepet"
        value={`${data.picks.length}/${data.top_n}`}
        sub={`${weightingLabel(data.weighting)} · sektör cap ${data.sector_cap}`}
      />
      <MetricTile
        icon={<ShieldCheck size={15} />}
        label="Stop"
        value={formatPct(-data.stop_loss_pct, true, 0)}
        sub="kapanış bazlı · stop parası PPF'te"
        tone="text-warn"
      />
      <MetricTile
        icon={<ArrowRightLeft size={15} />}
        label="Kayma"
        value={`${data.drift.changed_count}`}
        sub={`son prod: ${data.latest_signal_date ?? '—'} · rejim ${data.regime ?? '—'}`}
        tone={data.drift.changed_count > 0 ? 'text-warn' : 'text-pos'}
      />
    </div>
  )
}

function MetricTile({
  icon,
  label,
  value,
  sub,
  tone = 'text-foreground',
}: {
  icon: ReactNode
  label: string
  value: string
  sub: string
  tone?: string
}) {
  return (
    <div className="rounded-lg border border-border bg-card p-4">
      <div className="flex items-center justify-between gap-3">
        <span className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">{label}</span>
        <span className="text-muted-foreground">{icon}</span>
      </div>
      <div className={cn('mt-2 font-mono text-xl font-bold tabular-nums', tone)}>{value}</div>
      <div className="mt-1 truncate font-mono text-[11px] text-muted-foreground">{sub}</div>
    </div>
  )
}

function SingleWarning({ data }: { data: MonthlyStrategyResponse }) {
  const message = (() => {
    if (!data.opening_snapshot_available) {
      return `Bu ay ilk işlem günü snapshotı bulunamadı; ekran ${data.snapshot_date ?? 'en erken kayıt'} tarihli listeyi kullanıyor.`
    }
    if (!data.drift.is_latest_same_snapshot) {
      return `Son prod listesi ${data.latest_signal_date ?? 'güncel tarih'} itibarıyla değişmiş olabilir; aylık stratejide ${data.snapshot_date} sepeti sabit kalır.`
    }
    return 'Açılış snapshotı güncel listeyle aynı; emir fiyatını yine 10:30 civarında kontrol et.'
  })()

  return (
    <div className="mt-4 flex items-start gap-3 rounded-lg border border-warn/35 bg-warn/10 px-4 py-3">
      <AlertTriangle size={16} className="mt-0.5 shrink-0 text-warn" />
      <div>
        <div className="font-mono text-[10px] font-semibold uppercase tracking-widest text-warn">Tek uyarı</div>
        <p className="mt-1 font-mono text-xs leading-relaxed text-foreground">{message}</p>
      </div>
    </div>
  )
}

function ExecutionPanel({ data }: { data: MonthlyStrategyResponse }) {
  const steps = [
    { k: '01', title: 'Sepeti kilitle', body: `${data.snapshot_date ?? 'açılış'} listesindeki ${data.picks.length} hisse dışına çıkma.` },
    { k: '02', title: 'Eşit böl', body: `Her hisseye yaklaşık ${formatPct(data.picks[0]?.target_weight ?? 0, false, 2)} ayır.` },
    { k: '03', title: 'Ay içinde bekle', body: 'Yeni gelen prod hisselerini aynı ay içinde kovalamadan sepeti tut.' },
    { k: '04', title: 'Stopu uygula', body: `${formatPct(-data.stop_loss_pct, true, 0)} kapanış stopu çalışırsa sat; T+2'de gelen parayı PPF'e park et, yeni sepet gününe kadar orada kalsın.` },
    { k: '05', title: 'Sonraki ay yenile', body: 'Yeni ayın ilk işlem günü düşeni sat, yeni gireni al.' },
  ]

  return (
    <section className="rounded-lg border border-border bg-card">
      <div className="flex items-center gap-2 border-b border-border px-4 py-3">
        <ClipboardCheck size={15} className="text-muted-foreground" />
        <h2 className="font-mono text-xs font-semibold uppercase tracking-widest text-muted-foreground">
          Uygulama Akışı
        </h2>
      </div>
      <div className="divide-y divide-border/70">
        {steps.map((step) => (
          <div key={step.k} className="grid grid-cols-[42px_1fr] gap-3 px-4 py-3">
            <span className="font-mono text-[11px] text-muted-foreground">{step.k}</span>
            <div>
              <div className="font-mono text-xs font-semibold text-foreground">{step.title}</div>
              <p className="mt-0.5 font-mono text-[11px] leading-relaxed text-muted-foreground">{step.body}</p>
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}

function AllocationPanel({
  capital,
  setCapital,
  data,
  quotes,
}: {
  capital: number
  setCapital: (value: number) => void
  data: MonthlyStrategyResponse
  quotes: Record<string, LiveQuote>
}) {
  const targetWeight = data.picks[0]?.target_weight ?? 0
  const targetPerName = capital * targetWeight
  const estimatedUsed = data.picks.reduce((sum, pick) => {
    const price = planPrice(pick, quotes)
    if (!price || price <= 0) return sum
    return sum + Math.floor(targetPerName / price) * price
  }, 0)

  return (
    <section className="rounded-lg border border-border bg-card">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-4 py-3">
        <div className="flex items-center gap-2">
          <Wallet size={15} className="text-muted-foreground" />
          <h2 className="font-mono text-xs font-semibold uppercase tracking-widest text-muted-foreground">
            Sermaye ve lot
          </h2>
        </div>
        <label className="flex items-center gap-2 rounded border border-border bg-background/45 px-3 py-1.5">
          <span className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">TL</span>
          <input
            type="number"
            min={0}
            step={10_000}
            value={capital}
            onChange={(event) => setCapital(Math.max(0, Number(event.target.value) || 0))}
            className="w-32 bg-transparent text-right font-mono text-sm font-semibold tabular-nums text-foreground outline-none"
            aria-label="Sermaye tutarı"
          />
        </label>
      </div>

      <div className="grid grid-cols-2 gap-3 p-4 lg:grid-cols-4">
        <MiniStat label="Hisse başı" value={formatTryAmount(targetPerName)} />
        <MiniStat label="Hedef ağırlık" value={formatPct(targetWeight, false, 2)} />
        <MiniStat label="Tahmini kullanım" value={formatTryAmount(estimatedUsed)} />
        <MiniStat label="Yuvarlama nakdi" value={formatTryAmount(Math.max(0, capital - estimatedUsed))} />
      </div>

      <div className="border-t border-border px-4 py-3 font-mono text-[11px] leading-relaxed text-muted-foreground">
        Lotlar canlı fiyat varsa canlıya, yoksa sinyal kapanış fiyatına göre aşağı yuvarlanır. Kalan nakit bir sonraki aya kadar
        zorla dağıtılmaz.
      </div>
    </section>
  )
}

function MiniStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded border border-border bg-background/35 px-3 py-2">
      <div className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">{label}</div>
      <div className="mt-1 font-mono text-sm font-semibold tabular-nums text-foreground">{value}</div>
    </div>
  )
}

function OperationsDashboard({
  data,
  capital,
  quotes,
  pastMonth = false,
}: {
  data: MonthlyStrategyResponse
  capital: number
  quotes: Record<string, LiveQuote>
  pastMonth?: boolean
}) {
  if (!data.operations) return null


  const live = buildLiveOperations(data.picks, quotes, capital)
  const stats = buildLiveBasketStats(data.picks, quotes, capital)
  const summary = data.operations.summary
  const liquidityRows = buildLiquidityRows(data, capital)
  const highLiquidity = liquidityRows.filter((row) => row.risk === 'high').length
  const nextAction = live.breached > 0
    ? 'Stop ihlali var; kapanış fiyatını teyit et.'
    : live.near > 0
      ? 'Stopa yaklaşan hisseleri kapanışta kontrol et.'
      : summary.next_action

  return (
    <section className="mt-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <OperationMetric
          icon={<Activity size={15} />}
          label={pastMonth ? 'Dönem sonucu' : 'Canlı sepet'}
          value={formatPct(stats.pnlPct)}
          sub={formatSignedTryAmount(stats.pnlTl)}
          tone={returnTone(stats.pnlPct)}
        />
        <OperationMetric
          icon={<BellRing size={15} />}
          label="Stop alarmı"
          value={`${live.stopped + live.breached + live.near}`}
          sub={`${live.stopped} satıldı · ${live.breached} stop · ${live.near} yakın`}
          tone={live.stopped + live.breached > 0 ? 'text-neg' : live.near > 0 ? 'text-warn' : 'text-pos'}
        />
        <OperationMetric
          icon={<Gauge size={15} />}
          label="Likidite"
          value={`${highLiquidity}`}
          sub="yüksek dikkat"
          tone={highLiquidity > 0 ? 'text-warn' : 'text-pos'}
        />
        <OperationMetric
          icon={<RadioTower size={15} />}
          label="Makro risk"
          value={macroRiskLabel(data.operations.macro_risk.level)}
          sub={`skor ${data.operations.macro_risk.score}/100`}
          tone={macroRiskTone(data.operations.macro_risk.level)}
        />
        <OperationMetric
          icon={<ListChecks size={15} />}
          label="Audit"
          value={summary.status === 'attention' ? 'Dikkat' : 'Temiz'}
          sub={nextAction}
          tone={summary.status === 'attention' || live.breached + live.near + highLiquidity > 0 ? 'text-warn' : 'text-pos'}
        />
      </div>

      <LiveBasketStatsPanel stats={stats} pastMonth={pastMonth} />

      <div className="mt-4 grid gap-4 xl:grid-cols-[1.25fr_0.95fr]">
        <StopWatchPanel picks={data.picks} quotes={quotes} pastMonth={pastMonth} />
        <ChecklistPanel data={data} />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <LiquidityPanel data={data} capital={capital} />
        <MacroRiskPanel data={data} />
        <MonthlyJournalPanel data={data} />
      </div>
    </section>
  )
}

function OperationMetric({
  icon,
  label,
  value,
  sub,
  tone,
}: {
  icon: ReactNode
  label: string
  value: string
  sub: string
  tone: string
}) {
  return (
    <div className="rounded-lg border border-border bg-card p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">{label}</span>
        <span className="text-muted-foreground">{icon}</span>
      </div>
      <div className={cn('mt-2 font-mono text-xl font-bold tabular-nums', tone)}>{value}</div>
      <div className="mt-1 line-clamp-2 font-mono text-[11px] leading-snug text-muted-foreground">{sub}</div>
    </div>
  )
}

function LiveBasketStatsPanel({
  stats,
  pastMonth = false,
}: {
  stats: LiveBasketStats
  pastMonth?: boolean
}) {
  const sourceSummary = Object.entries(stats.sourceCounts)
    .map(([source, count]) => `${source}: ${count}`)
    .join(' · ')
  const coverageText = `${stats.liveQuoteCount}/${stats.positions.length} ${pastMonth ? 'fiyatlı' : 'canlı'}`
  const bestText = stats.best ? `${stats.best.symbol} ${formatPct(stats.best.pnlPct)}` : '—'
  const worstText = stats.worst ? `${stats.worst.symbol} ${formatPct(stats.worst.pnlPct)}` : '—'
  const nearestStopText = stats.nearestStop
    ? `${stats.nearestStop.symbol} ${formatPct(stats.nearestStop.stopDistancePct, false, 1)}`
    : '—'

  return (
    <section className="mt-4 rounded-lg border border-border bg-card">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3">
        <div className="flex items-center gap-2">
          <BarChart3 size={15} className="text-muted-foreground" />
          <h2 className="font-mono text-xs font-semibold uppercase tracking-widest text-muted-foreground">
            {pastMonth ? 'Dönem çıkışı sepet istatistikleri' : 'Canlı sepet istatistikleri'}
          </h2>
        </div>
        <span className="font-mono text-[11px] text-muted-foreground">
          {pastMonth ? 'fiyatlar planlı t+1 rebalance çıkışıdır' : 'fiyatlar 60 sn aralıkla yenilenir'}
        </span>
      </div>

      <div className="grid gap-px bg-border/70 sm:grid-cols-2 xl:grid-cols-4">
        <LiveStatCell label={pastMonth ? 'Dönem çıkış değeri' : 'Piyasa değeri'} value={formatTryAmount(stats.marketValueTl)} sub={`giriş maliyeti ${formatTryAmount(stats.entryCostTl)}`} />
        <LiveStatCell label={pastMonth ? 'Dönem P/L' : 'Canlı P/L'} value={formatSignedTryAmount(stats.pnlTl)} sub={formatPct(stats.pnlPct)} tone={returnTone(stats.pnlPct)} />
        <LiveStatCell label="Bugünkü etki" value={pastMonth ? '—' : formatSignedTryAmount(stats.dailyPnlTl)} sub={pastMonth ? 'geçmiş ay' : formatPct(stats.dailyPctOnEntryCost)} tone={pastMonth ? undefined : returnTone(stats.dailyPctOnEntryCost)} />
        <LiveStatCell label="Nakit tamponu" value={formatTryAmount(stats.cashTl)} sub="lot yuvarlama sonrası" />
        <LiveStatCell label="Veri kapsamı" value={coverageText} sub={formatPct(stats.coveragePct, false, 0)} tone={stats.fallbackCount ? 'text-warn' : 'text-pos'} />
        <LiveStatCell label="Kazanan / kaybeden" value={`${stats.winners}/${stats.losers}`} sub={`${stats.flat} yatay`} />
        <LiveStatCell label="En güçlü" value={bestText} tone={stats.best ? returnTone(stats.best.pnlPct) : 'text-muted-foreground'} sub={stats.best ? formatTryAmount(stats.best.marketValueTl) : '—'} />
        <LiveStatCell label="En zayıf" value={worstText} tone={stats.worst ? returnTone(stats.worst.pnlPct) : 'text-muted-foreground'} sub={stats.worst ? formatTryAmount(stats.worst.marketValueTl) : '—'} />
        <LiveStatCell label="Stopa en yakın" value={nearestStopText} tone={stats.nearestStop && (stats.nearestStop.stopDistancePct ?? 0) <= 0.03 ? 'text-warn' : 'text-foreground'} sub={stats.nearestStop ? formatTryAmount(stats.nearestStop.currentPrice) : '—'} />
        <LiveStatCell label='Fiyat kaynağı' value={sourceSummary || 'fallback'} sub={`${stats.fallbackCount} snapshot fiyatı`} tone={stats.fallbackCount ? 'text-warn' : 'text-foreground'} />
        <LiveStatCell label={pastMonth ? 'Fiyat zamanı' : 'Son quote'} value={pastMonth ? 't+1 dönem çıkışı' : formatQuoteTs(stats.latestQuoteTs)} sub={pastMonth ? 'sonraki rebalance dolumu' : 'borsa/veri sağlayıcı zamanı'} />
        <LiveStatCell label="Pozisyon sayısı" value={`${stats.positions.length}`} sub="aylık sepet" />
      </div>
    </section>
  )
}

function LiveStatCell({
  label,
  value,
  sub,
  tone = 'text-foreground',
}: {
  label: string
  value: string
  sub: string
  tone?: string
}) {
  return (
    <div className="min-w-0 bg-card px-4 py-3">
      <div className="flex items-center justify-between gap-2">
        <span className="truncate font-mono text-[10px] uppercase tracking-widest text-muted-foreground">{label}</span>
        <DatabaseZap size={13} className="shrink-0 text-muted-foreground" />
      </div>
      <div className={cn('mt-1 truncate font-mono text-base font-bold tabular-nums', tone)}>{value}</div>
      <div className="mt-0.5 truncate font-mono text-[11px] text-muted-foreground">{sub}</div>
    </div>
  )
}

function StopWatchPanel({
  picks,
  quotes,
  pastMonth = false,
}: {
  picks: MonthlyStrategyPick[]
  quotes: Record<string, LiveQuote>
  pastMonth?: boolean
}) {
  // Past periods are audited at their planned t+1 exit closes — calling those
  // prices "canlı" was exactly the RALYH confusion; label the mode honestly.
  const priceLabel = pastMonth ? 'Dönem çıkışı' : 'Canlı'
  const rows = picks
    .map((pick) => {
      const status = pickStopStatus(pick, livePrice(pick, quotes))
      // A stop-sold position is frozen at its actual breaching close (cash) —
      // the live quote must not move its row anymore.
      const price = status === 'stopped'
        ? (pick.stop_exit_price ?? pick.stop_price)
        : livePrice(pick, quotes)
      const entry = pick.entry_price ?? pick.last_price
      const distance = status !== 'stopped' && price && pick.stop_price ? price / pick.stop_price - 1 : null
      const move = price && entry ? price / entry - 1 : null
      return { pick, price, distance, move, status }
    })
    .sort((a, b) => stopPriority(a.status) - stopPriority(b.status) || (a.distance ?? 99) - (b.distance ?? 99))

  return (
    <section className="rounded-lg border border-border bg-card">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3">
        <div className="flex items-center gap-2">
          <BellRing size={15} className="text-muted-foreground" />
          <h2 className="font-mono text-xs font-semibold uppercase tracking-widest text-muted-foreground">
            {pastMonth ? 'Ay içi stop takibi' : 'Canlı stop takibi'}
          </h2>
        </div>
        <span className="font-mono text-[11px] text-muted-foreground">kapanış bazlı karar</span>
      </div>
      <div className="divide-y divide-border/60">
        {rows.map(({ pick, price, distance, move, status }) => (
          <div key={pick.symbol} className="grid gap-3 px-4 py-3 sm:grid-cols-[1fr_110px_110px_92px] sm:items-center">
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <Link
                  to="/stocks/$symbol"
                  params={{ symbol: pick.symbol }}
                  className="font-mono text-sm font-semibold text-foreground transition-colors hover:text-accent"
                >
                  {pick.symbol}
                </Link>
                <span className={cn('rounded border px-2 py-0.5 font-mono text-[10px]', stopCodeTone(status))}>
                  {stopCodeLabel(status)}
                </span>
              </div>
              <div className="mt-0.5 truncate font-mono text-[10px] text-muted-foreground">
                stop {formatTryAmount(pick.stop_price)} · {stopAction(status)}
              </div>
            </div>
            <CompactValue label={priceLabel} value={formatTryAmount(price)} />
            <CompactValue label="Girişe göre" value={formatPct(move)} tone={returnTone(move)} />
            <CompactValue label="Stop mesafe" value={formatPct(distance, false, 1)} tone={status === 'ok' ? 'text-pos' : status === 'watch' || status === 'near' ? 'text-warn' : 'text-neg'} />
          </div>
        ))}
      </div>
    </section>
  )
}

function ChecklistPanel({ data }: { data: MonthlyStrategyResponse }) {
  const items = data.operations?.checklist ?? []
  return (
    <section className="rounded-lg border border-border bg-card">
      <div className="flex items-center gap-2 border-b border-border px-4 py-3">
        <ClipboardCheck size={15} className="text-muted-foreground" />
        <h2 className="font-mono text-xs font-semibold uppercase tracking-widest text-muted-foreground">
          Ay başı kontrolü
        </h2>
      </div>
      <div className="divide-y divide-border/60">
        {items.map((item) => (
          <div key={item.id} className="grid grid-cols-[24px_1fr] gap-3 px-4 py-3">
            <span className={cn('mt-0.5', operationStatusTone(item.status))}>
              {item.status === 'done' ? <CheckCircle2 size={16} /> : item.status === 'attention' ? <AlertTriangle size={16} /> : <CircleDashed size={16} />}
            </span>
            <div className="min-w-0">
              <div className="font-mono text-xs font-semibold text-foreground">{item.title}</div>
              <p className="mt-0.5 font-mono text-[11px] leading-relaxed text-muted-foreground">{item.detail}</p>
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}

function LiquidityPanel({ data, capital }: { data: MonthlyStrategyResponse; capital: number }) {
  const rows = buildLiquidityRows(data, capital)
  return (
    <section className="rounded-lg border border-border bg-card">
      <div className="flex items-center gap-2 border-b border-border px-4 py-3">
        <Gauge size={15} className="text-muted-foreground" />
        <h2 className="font-mono text-xs font-semibold uppercase tracking-widest text-muted-foreground">
          Emir riski
        </h2>
      </div>
      <div className="divide-y divide-border/60">
        {rows.slice(0, 6).map((row) => (
          <div key={row.symbol} className="grid grid-cols-[1fr_82px_78px] gap-3 px-4 py-3">
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs font-semibold text-foreground">{row.symbol}</span>
                <span className={cn('rounded border px-1.5 py-0.5 font-mono text-[9px]', liquidityTone(row.risk))}>
                  {liquidityLabel(row.risk)}
                </span>
              </div>
              <div className="mt-0.5 truncate font-mono text-[10px] text-muted-foreground">
                ADV {formatTryAmount(row.avg_volume_tl)}
              </div>
            </div>
            <CompactValue label="Emir" value={formatTryAmount(row.target_order_tl)} />
            <CompactValue label="ADV payı" value={formatPct(row.order_adv_pct, false, 2)} tone={liquidityTextTone(row.risk)} />
          </div>
        ))}
      </div>
      <p className="border-t border-border px-4 py-3 font-mono text-[11px] leading-relaxed text-muted-foreground">
        Yüksek risk satırlarında tek fiyatı kovalamadan limitli ve parçalı emir daha sağlıklı olur.
      </p>
    </section>
  )
}

function MacroRiskPanel({ data }: { data: MonthlyStrategyResponse }) {
  const risk = data.operations?.macro_risk
  if (!risk) return null
  const band = risk.exposure_band
  return (
    <section className="rounded-lg border border-border bg-card">
      <div className="flex items-center gap-2 border-b border-border px-4 py-3">
        <RadioTower size={15} className="text-muted-foreground" />
        <h2 className="font-mono text-xs font-semibold uppercase tracking-widest text-muted-foreground">
          Makro risk
        </h2>
      </div>
      <div className="p-4">
        <div className="flex items-center justify-between gap-3">
          <span className={cn('rounded border px-2.5 py-1 font-mono text-xs font-semibold', macroRiskBadge(risk.level))}>
            {macroRiskLabel(risk.level)}
          </span>
          <span className="font-mono text-lg font-bold tabular-nums text-foreground">{risk.score}/100</span>
        </div>
        <div className="mt-3 grid grid-cols-2 gap-2">
          {risk.indicators.map((indicator) => (
            <CompactValue
              key={indicator.id}
              label={indicator.label}
              value={formatMacroIndicator(indicator.id, indicator.value)}
            />
          ))}
        </div>
        {band && (
          <div className="mt-3 rounded border border-border bg-background/35 px-3 py-2 font-mono text-[11px] text-muted-foreground">
            Araştırma bandı: {formatPct(band[0], false, 0)} - {formatPct(band[1], false, 0)}. Sepet otomatik değişmez.
          </div>
        )}
      </div>
      <p className="border-t border-border px-4 py-3 font-mono text-[11px] leading-relaxed text-muted-foreground">
        {risk.recommended_action}
      </p>
    </section>
  )
}

function MonthlyJournalPanel({ data }: { data: MonthlyStrategyResponse }) {
  const journal = data.operations?.monthly_journal
  if (!journal) return null
  return (
    <section className="rounded-lg border border-border bg-card">
      <div className="flex items-center gap-2 border-b border-border px-4 py-3">
        <TrendingUp size={15} className="text-muted-foreground" />
        <h2 className="font-mono text-xs font-semibold uppercase tracking-widest text-muted-foreground">
          Aylık günlük
        </h2>
      </div>
      {journal.status === 'closed' ? (
        <div className="grid grid-cols-2 gap-3 p-4">
          <MiniStat label="Strateji" value={formatPct(journal.strategy_ret)} />
          <MiniStat label="BIST" value={formatPct(journal.benchmark_ret)} />
          <MiniStat label="Fark" value={formatPct(journal.excess_ret)} />
          <MiniStat label="Sonuç" value={journal.beat_benchmark ? 'Yendi' : 'Geride'} />
        </div>
      ) : (
        <div className="p-4">
          <div className="flex items-center gap-2 text-warn">
            <CircleDashed size={16} />
            <span className="font-mono text-sm font-semibold">Ay açık</span>
          </div>
          <p className="mt-2 font-mono text-[11px] leading-relaxed text-muted-foreground">{journal.note}</p>
        </div>
      )}
      <div className="border-t border-border px-4 py-3 font-mono text-[11px] leading-relaxed text-muted-foreground">
        {journal.status === 'closed' ? journal.note : `Snapshot: ${data.snapshot_date ?? '—'} · son prod: ${data.latest_signal_date ?? '—'}`}
      </div>
    </section>
  )
}

function CompactValue({
  label,
  value,
  tone = 'text-foreground',
}: {
  label: string
  value: string
  tone?: string
}) {
  return (
    <div className="min-w-0">
      <div className="truncate font-mono text-[9px] uppercase tracking-widest text-muted-foreground">{label}</div>
      <div className={cn('mt-0.5 truncate font-mono text-xs font-semibold tabular-nums', tone)}>{value}</div>
    </div>
  )
}

function BasketTable({
  capital,
  picks,
  quotes,
  weighting,
  pastMonth = false,
}: {
  capital: number
  picks: MonthlyStrategyPick[]
  quotes: Record<string, LiveQuote>
  weighting: MonthlyStrategyResponse['weighting']
  pastMonth?: boolean
}) {
  const priceLabel = pastMonth ? 'Dönem çıkışı' : 'Canlı'

  const targetWeight = picks[0]?.target_weight ?? 0
  const rows = picks.map((pick) => {
    const quote = quotes[pick.symbol]
    const price = livePrice(pick, quotes)
    const entry = pick.entry_price ?? pick.last_price
    const targetTl = capital * (pick.target_weight || targetWeight)
    const anchor = planPrice(pick, quotes)
    const lots = anchor && anchor > 0 ? Math.floor(targetTl / anchor) : null
    const move = price && entry ? price / entry - 1 : null
    const status = stopStatus(price, pick.stop_price)
    return { pick, quote, price, entry, targetTl, lots, move, status }
  })

  return (
    <section className="mt-5 rounded-lg border border-border bg-card">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3">
        <h2 className="font-mono text-xs font-semibold uppercase tracking-widest text-muted-foreground">
          Ayın açılış sepeti
        </h2>
        <span className="font-mono text-[11px] text-muted-foreground">
          {picks.length} hisse · {weightingLabel(weighting)} · kapanış stopu
        </span>
      </div>

      <div className="divide-y divide-border/60 md:hidden">
        {rows.map(({ pick, quote, price, entry, targetTl, lots, move, status }) => (
          <div key={pick.symbol} className="px-4 py-3">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-[11px] text-muted-foreground">{pick.rank}</span>
                  <Link
                    to="/stocks/$symbol"
                    params={{ symbol: pick.symbol }}
                    className="font-mono text-sm font-semibold text-foreground transition-colors hover:text-accent"
                  >
                    {pick.symbol}
                  </Link>
                  <span className={cn('rounded px-1.5 py-0.5 font-mono text-[9px]', labelColor(pick.label))}>
                    {pick.label}
                  </span>
                </div>
                <div className="mt-0.5 truncate font-mono text-[10px] text-muted-foreground">
                  {pick.company_name ?? pick.sector ?? '—'}
                </div>
              </div>
              <span className={cn('shrink-0 rounded border px-2 py-1 font-mono text-[10px]', status.tone)}>
                {status.label}
              </span>
            </div>

            <div className="mt-3 grid grid-cols-3 gap-2">
              <MobileField label={priceLabel} value={formatTryAmount(price)} sub={quote?.change_pct !== null && quote?.change_pct !== undefined ? formatPct(quote.change_pct) : undefined} tone={quote?.change_pct !== undefined && quote.change_pct !== null ? returnTone(quote.change_pct) : undefined} />
              <MobileField label="Girişe göre" value={formatPct(move)} tone={returnTone(move)} />
              <MobileField label="Stop" value={formatTryAmount(pick.stop_price)} tone={status.label === 'Stop' ? 'text-neg' : status.label === 'Yakın' ? 'text-warn' : undefined} />
              <MobileField label="Giriş" value={formatTryAmount(entry)} />
              <MobileField label="Hedef TL" value={formatTryAmount(targetTl)} />
              <MobileField label="Lot" value={lots?.toLocaleString('tr-TR') ?? '—'} />
            </div>
          </div>
        ))}
      </div>

      <div className="hidden overflow-x-auto md:block">
        <table className="w-full min-w-[1120px] font-mono text-xs">
          <thead>
            <tr className="border-b border-border text-left text-[10px] uppercase tracking-widest text-muted-foreground">
              <th className="px-4 py-2">#</th>
              <th className="px-4 py-2">Hisse</th>
              <th className="px-4 py-2">Sektör</th>
              <th className="px-4 py-2 text-right">Skor</th>
              <th className="px-4 py-2 text-right">Giriş</th>
              <th className="px-4 py-2 text-right">{priceLabel}</th>
              <th className="px-4 py-2 text-right">Girişe göre</th>
              <th className="px-4 py-2 text-right">Hedef TL</th>
              <th className="px-4 py-2 text-right">Lot</th>
              <th className="px-4 py-2 text-right">Stop</th>
              <th className="px-4 py-2 text-right">Durum</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ pick, quote, price, entry, targetTl, lots, move, status }) => {
              return (
                <tr key={pick.symbol} className="border-b border-border/55 align-middle last:border-b-0">
                  <td className="px-4 py-3 text-muted-foreground">{pick.rank}</td>
                  <td className="px-4 py-3">
                    <Link
                      to="/stocks/$symbol"
                      params={{ symbol: pick.symbol }}
                      className="font-semibold text-foreground transition-colors hover:text-accent"
                    >
                      {pick.symbol}
                    </Link>
                    <div className="mt-0.5 max-w-[240px] truncate text-[11px] text-muted-foreground">
                      {pick.company_name ?? '—'}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-muted-foreground">{pick.sector ?? '—'}</td>
                  <td className="px-4 py-3 text-right">
                    <div className={cn('font-bold tabular-nums', scoreColor(pick.combined_score))}>
                      {formatNumber(pick.combined_score, 1)}
                    </div>
                    <span className={cn('mt-1 inline-flex rounded px-1.5 py-0.5 text-[10px]', labelColor(pick.label))}>
                      {pick.label}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums">{formatTryAmount(entry)}</td>
                  <td className="px-4 py-3 text-right tabular-nums">
                    <span className="font-semibold text-foreground">{formatTryAmount(price)}</span>
                    {quote?.change_pct !== null && quote?.change_pct !== undefined && (
                      <div className={cn('mt-0.5 text-[11px]', quote.change_pct >= 0 ? 'text-pos' : 'text-neg-soft')}>
                        {formatPct(quote.change_pct)}
                      </div>
                    )}
                  </td>
                  <td className={cn('px-4 py-3 text-right font-semibold tabular-nums', returnTone(move))}>
                    {formatPct(move)}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums">{formatTryAmount(targetTl)}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{lots?.toLocaleString('tr-TR') ?? '—'}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{formatTryAmount(pick.stop_price)}</td>
                  <td className="px-4 py-3 text-right">
                    <span className={cn('inline-flex rounded border px-2 py-1 text-[10px]', status.tone)}>
                      {status.label}
                    </span>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function MobileField({
  label,
  value,
  sub,
  tone = 'text-foreground',
}: {
  label: string
  value: string
  sub?: string
  tone?: string
}) {
  return (
    <div className="min-w-0 rounded border border-border bg-background/30 px-2 py-1.5">
      <div className="truncate font-mono text-[9px] uppercase tracking-widest text-muted-foreground">{label}</div>
      <div className={cn('mt-0.5 truncate font-mono text-[11px] font-semibold tabular-nums', tone)}>{value}</div>
      {sub && <div className={cn('mt-0.5 truncate font-mono text-[10px] tabular-nums', tone)}>{sub}</div>}
    </div>
  )
}

function DriftPanel({ data }: { data: MonthlyStrategyResponse }) {
  return (
    <section className="rounded-lg border border-border bg-card">
      <div className="flex items-center gap-2 border-b border-border px-4 py-3">
        <ArrowRightLeft size={15} className="text-muted-foreground" />
        <h2 className="font-mono text-xs font-semibold uppercase tracking-widest text-muted-foreground">
          Prod kayması
        </h2>
      </div>
      <div className="grid gap-4 p-4 sm:grid-cols-2">
        <SymbolGroup title="Açılışta vardı, son listede yok" symbols={data.drift.removed_from_latest} tone="warn" />
        <SymbolGroup title="Son listede var, açılışta yok" symbols={data.drift.added_in_latest} tone="pos" />
      </div>
      <div className="border-t border-border px-4 py-3 font-mono text-[11px] text-muted-foreground">
        Örtüşen hisse: {data.drift.overlap_count}/{data.picks.length}. Aylık modelde bu kayma işlem tetiklemez; sadece izleme
        uyarısıdır.
      </div>
    </section>
  )
}

function SymbolGroup({ title, symbols, tone }: { title: string; symbols: string[]; tone: 'warn' | 'pos' }) {
  return (
    <div>
      <div className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">{title}</div>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {symbols.length === 0 && <span className="font-mono text-xs text-muted-foreground">yok</span>}
        {symbols.map((symbol) => (
          <span
            key={symbol}
            className={cn(
              'rounded border px-2 py-1 font-mono text-[11px]',
              tone === 'warn' ? 'border-warn/35 bg-warn/10 text-warn' : 'border-pos/30 bg-pos/10 text-pos',
            )}
          >
            {symbol}
          </span>
        ))}
      </div>
    </div>
  )
}

function EvidencePanel({ data }: { data: MonthlyStrategyResponse }) {
  const e = data.evidence
  return (
    <section className="rounded-lg border border-border bg-card">
      <div className="flex items-center gap-2 border-b border-border px-4 py-3">
        <ShieldCheck size={15} className="text-muted-foreground" />
        <h2 className="font-mono text-xs font-semibold uppercase tracking-widest text-muted-foreground">
          Backtest notu
        </h2>
        {e?.computed_at && (
          <span className="ml-auto font-mono text-[10px] text-muted-foreground/70">
            koşu: {e.computed_at}
          </span>
        )}
      </div>
      {e ? (
        <>
          <div className="grid grid-cols-2 gap-3 p-4 lg:grid-cols-3">
            <MiniStat label="Baz final" value={`${formatNumber(e.baseline_final_equity_x, 2)}x`} />
            <MiniStat label="Stop final" value={`${formatNumber(e.stop_cash_final_equity_x, 2)}x`} />
            <MiniStat label="DD iyileşme" value={`${formatPct(e.baseline_max_drawdown, true, 1)} → ${formatPct(e.stop_cash_max_drawdown, true, 1)}`} />
            <MiniStat label="Baz CAGR" value={formatPct(e.baseline_cagr, false, 1)} />
            <MiniStat label="Stop CAGR" value={formatPct(e.stop_cash_cagr, false, 1)} />
            <MiniStat
              label="Kural"
              value={`-${Math.round((e.stop_loss_pct ?? 0.10) * 100)}% stop · PPF ${formatPct(e.ppf_annual_assumption ?? 0, false, 0)} vars.`}
            />
          </div>
          <p className="border-t border-border px-4 py-3 font-mono text-[11px] leading-relaxed text-muted-foreground">
            {e.note}
          </p>
        </>
      ) : (
        <p className="p-4 font-mono text-[11px] leading-relaxed text-muted-foreground">
          Stop A/B kanıtı henüz üretilmedi — haftalık backtest koşusu sonrası burada
          güncel motorla hesaplanmış baz vs stop karşılaştırması görünecek.
        </p>
      )}
    </section>
  )
}

function buildLiveOperations(
  picks: MonthlyStrategyPick[],
  quotes: Record<string, LiveQuote>,
  capital: number,
) {
  let basketMove = 0
  let stopped = 0
  let breached = 0
  let near = 0
  let watch = 0

  for (const pick of picks) {
    const status = pickStopStatus(pick, livePrice(pick, quotes))
    const price = status === 'stopped' ? pick.stop_price : livePrice(pick, quotes)
    const entry = pick.entry_price ?? pick.last_price
    if (price && entry) {
      basketMove += (pick.target_weight ?? 0) * (price / entry - 1)
    }
    if (status === 'stopped') stopped += 1
    if (status === 'breached') breached += 1
    if (status === 'near') near += 1
    if (status === 'watch') watch += 1
  }

  return {
    basketMove,
    estimatedPnl: capital * basketMove,
    stopped,
    breached,
    near,
    watch,
  }
}

function buildLiquidityRows(data: MonthlyStrategyResponse, capital: number) {
  const rows = data.operations?.liquidity.rows ?? []
  const bySymbol = new Map(data.picks.map((pick) => [pick.symbol, pick]))
  return rows
    .map((row) => {
      const pick = bySymbol.get(row.symbol)
      const targetWeight = pick?.target_weight ?? (data.picks.length ? 1 / data.picks.length : 0)
      const targetOrderTl = capital * targetWeight
      const orderAdvPct = row.avg_volume_tl && row.avg_volume_tl > 0 ? targetOrderTl / row.avg_volume_tl : null
      const risk = liquidityRisk(row.avg_volume_tl, orderAdvPct, data.operations?.liquidity.min_avg_volume_tl ?? 50_000_000)
      return {
        ...row,
        target_order_tl: targetOrderTl,
        order_adv_pct: orderAdvPct,
        risk,
      }
    })
    .sort((a, b) => liquidityPriority(a.risk) - liquidityPriority(b.risk) || (a.rank ?? 99) - (b.rank ?? 99))
}

function stopStatusCode(price: number | null, stop: number | null): StopMonitorStatus {
  if (!price || !stop) return 'missing'
  if (price <= stop) return 'breached'
  const distance = price / stop - 1
  if (distance <= 0.03) return 'near'
  if (distance <= 0.08) return 'watch'
  return 'ok'
}

/** Sticky stop-out (a past close breached → sold per the rule) wins over
 * whatever the live price says today. */
function pickStopStatus(pick: MonthlyStrategyPick, price: number | null): StopMonitorStatus {
  if (pick.stopped_out) return 'stopped'
  return stopStatusCode(price, pick.stop_price)
}

function stopPriority(status: StopMonitorStatus): number {
  return { stopped: 0, breached: 1, near: 2, watch: 3, missing: 4, ok: 5 }[status]
}

function stopCodeLabel(status: StopMonitorStatus): string {
  return {
    stopped: 'Satıldı',
    breached: 'Stop',
    near: 'Yakın',
    watch: 'İzle',
    ok: 'Tut',
    missing: 'Veri yok',
  }[status]
}

function stopCodeTone(status: StopMonitorStatus): string {
  return {
    stopped: 'border-border bg-muted/60 text-muted-foreground',
    breached: 'border-neg/35 bg-neg/10 text-neg',
    near: 'border-warn/35 bg-warn/10 text-warn',
    watch: 'border-warn/25 bg-warn/5 text-warn',
    ok: 'border-pos/30 bg-pos/10 text-pos',
    missing: 'border-border bg-muted text-muted-foreground',
  }[status]
}

function stopAction(status: StopMonitorStatus): string {
  return {
    stopped: "satıldı, para PPF'te",
    breached: 'kapanışı teyit et',
    near: 'yakın takip',
    watch: 'alarm açık',
    ok: 'kural değişmedi',
    missing: 'manuel kontrol',
  }[status]
}

function operationStatusTone(status: 'done' | 'attention' | 'manual'): string {
  if (status === 'done') return 'text-pos'
  if (status === 'attention') return 'text-warn'
  return 'text-muted-foreground'
}

function liquidityRisk(
  avgVolumeTl: number | null,
  orderAdvPct: number | null,
  minAvgVolumeTl: number,
): LiquidityRisk {
  if (!avgVolumeTl || avgVolumeTl < minAvgVolumeTl || (orderAdvPct !== null && orderAdvPct >= 0.05)) return 'high'
  if (orderAdvPct !== null && orderAdvPct >= 0.02) return 'medium'
  return 'low'
}

function liquidityPriority(risk: LiquidityRisk): number {
  return { high: 0, medium: 1, low: 2 }[risk]
}

function liquidityLabel(risk: LiquidityRisk): string {
  return { high: 'Dikkat', medium: 'Orta', low: 'Rahat' }[risk]
}

function liquidityTone(risk: LiquidityRisk): string {
  return {
    high: 'border-warn/35 bg-warn/10 text-warn',
    medium: 'border-accent/30 bg-accent/10 text-accent',
    low: 'border-pos/30 bg-pos/10 text-pos',
  }[risk]
}

function liquidityTextTone(risk: LiquidityRisk): string {
  return { high: 'text-warn', medium: 'text-accent', low: 'text-pos' }[risk]
}

function macroRiskLabel(level: MacroRiskLevel): string {
  return { normal: 'Normal', elevated: 'Yüksek', high: 'Sert' }[level]
}

function macroRiskTone(level: MacroRiskLevel): string {
  return { normal: 'text-pos', elevated: 'text-warn', high: 'text-neg' }[level]
}

function macroRiskBadge(level: MacroRiskLevel): string {
  return {
    normal: 'border-pos/30 bg-pos/10 text-pos',
    elevated: 'border-warn/35 bg-warn/10 text-warn',
    high: 'border-neg/35 bg-neg/10 text-neg',
  }[level]
}

function formatMacroIndicator(id: string, value: string | number | null): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'string') return value
  if (id.includes('return') || id.includes('vol') || id.includes('drawdown')) return formatPct(value)
  return formatNumber(value, 2)
}

function formatSignedTryAmount(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  const sign = value > 0 ? '+' : value < 0 ? '-' : ''
  return `${sign}${formatTryAmount(Math.abs(value))}`
}

function formatQuoteTs(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('tr-TR', {
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

function livePrice(pick: MonthlyStrategyPick, quotes: Record<string, LiveQuote>): number | null {
  // Live means live: without a quote return null so consumers render "veri
  // yok" instead of pricing the position off the (possibly weeks-old)
  // opening-snapshot close.
  return quotes[pick.symbol]?.price ?? null
}

/** Planning price for lot/allocation math — any reasonable anchor will do. */
function planPrice(pick: MonthlyStrategyPick, quotes: Record<string, LiveQuote>): number | null {
  return quotes[pick.symbol]?.price ?? pick.entry_price ?? pick.last_price ?? null
}

function stopStatus(price: number | null, stop: number | null): { label: string; tone: string } {
  if (!price || !stop) return { label: 'Veri yok', tone: 'border-border bg-muted text-muted-foreground' }
  if (price <= stop) return { label: 'Stop', tone: 'border-neg/35 bg-neg/10 text-neg' }
  if (price / stop - 1 <= 0.03) return { label: 'Yakın', tone: 'border-warn/35 bg-warn/10 text-warn' }
  return { label: 'Tut', tone: 'border-pos/30 bg-pos/10 text-pos' }
}

function returnTone(value: number | null): string {
  if (value === null) return 'text-muted-foreground'
  if (value > 0) return 'text-pos'
  if (value < 0) return 'text-neg-soft'
  return 'text-muted-foreground'
}
