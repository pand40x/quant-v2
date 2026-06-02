import { createFileRoute } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'

import { fetchBacktestLatest, type V2BacktestMetrics } from '@/lib/api'
import { MonitorPageShell } from '@/components/MonitorChrome'
import { cn } from '@/lib/format'

export const Route = createFileRoute('/backtest')({
  component: () => <BacktestPage />,
})

function pct(x: number | undefined, d = 1): string {
  if (x === undefined || x === null || Number.isNaN(x)) return '—'
  return `${(x * 100).toFixed(d).replace('.', ',')}%`
}
function signed(x: number | undefined, d = 1): string {
  if (x === undefined || x === null || Number.isNaN(x)) return '—'
  return (x >= 0 ? '+' : '') + pct(x, d)
}
function num(x: number | undefined, d = 2): string {
  if (x === undefined || x === null || Number.isNaN(x)) return '—'
  return x.toFixed(d).replace('.', ',')
}
function retTone(x: number): string {
  return x > 0 ? 'text-pos' : x < 0 ? 'text-neg' : 'text-muted-foreground'
}

function Tile({ label, value, tone = 'text-foreground', sub }: { label: string; value: string; tone?: string; sub?: string }) {
  return (
    <div className="rounded-lg border border-border bg-card p-4">
      <div className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">{label}</div>
      <div className={cn('mt-1 font-mono text-2xl font-bold tabular-nums', tone)}>{value}</div>
      {sub && <div className="mt-0.5 font-mono text-[11px] text-muted-foreground">{sub}</div>}
    </div>
  )
}

function BacktestPage() {
  const { data, isLoading, isError } = useQuery({ queryKey: ['backtest'], queryFn: fetchBacktestLatest })
  return (
    <MonitorPageShell>
      <h1 className="font-mono text-2xl font-bold tracking-wider text-foreground">Backtest Raporu</h1>
      {data && (
        <p className="mt-1 font-mono text-xs text-muted-foreground">
          {data.start} → {data.end} · {num(data.years, 2)} yıl · ilk {data.top_n} · {data.rebalance} ·{' '}
          TRY nominal · {data.slippage_bps} bps slipaj
        </p>
      )}

      {isLoading && <div className="mt-4 font-mono text-xs text-muted-foreground">yükleniyor…</div>}
      {isError && <div className="mt-4 font-mono text-xs text-neg-soft">Backtest raporu yüklenemedi.</div>}

      {data && (
        <>
          <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            <Tile label="CAGR" value={pct(data.metrics.cagr)} tone="text-pos" sub={`BIST: ${pct(data.benchmark_metrics.cagr)}`} />
            <Tile label="Toplam Getiri" value={pct(data.metrics.total_return)} tone="text-pos" sub={`BIST: ${pct(data.benchmark_metrics.total_return)}`} />
            <Tile label="Sharpe" value={num(data.metrics.sharpe)} sub={`BIST: ${num(data.benchmark_metrics.sharpe)}`} />
            <Tile label="Maks. Düşüş" value={pct(data.metrics.max_drawdown)} tone="text-neg" sub={`BIST: ${pct(data.benchmark_metrics.max_drawdown)}`} />
            <Tile label="Final Sermaye" value={`${num(data.metrics.final_equity)}×`} tone="text-pos" sub={`BIST: ${num(data.benchmark_metrics.final_equity)}×`} />
          </div>

          <div className="mt-6 grid gap-4 xl:grid-cols-[1fr_1.4fr]">
            <div className="rounded-lg border border-border bg-card">
              <div className="border-b border-border px-4 py-3 font-mono text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                Strateji vs BIST100
              </div>
              <ComparisonTable m={data.metrics} b={data.benchmark_metrics} />
            </div>

            <div className="rounded-lg border border-border bg-card">
              <div className="border-b border-border px-4 py-3 font-mono text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                Rebalans Geçmişi · {data.rebalances.length} dönem
              </div>
              <div className="max-h-[460px] overflow-auto">
                <table className="w-full font-mono text-xs">
                  <thead className="sticky top-0 bg-card">
                    <tr className="border-b border-border text-left text-[10px] uppercase tracking-wide text-muted-foreground">
                      <th className="px-4 py-2">Tarih</th>
                      <th className="px-4 py-2">Seçimler</th>
                      <th className="px-4 py-2 text-right">Dönem</th>
                      <th className="px-4 py-2 text-right">BIST</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...data.rebalances].reverse().map((rb) => (
                      <tr key={rb.date} className="border-b border-border/50 align-top">
                        <td className="whitespace-nowrap px-4 py-2 text-muted-foreground">{rb.date}</td>
                        <td className="px-4 py-2 text-foreground">{rb.picks.join(', ')}</td>
                        <td className={cn('whitespace-nowrap px-4 py-2 text-right font-semibold', retTone(rb.ret))}>{signed(rb.ret)}</td>
                        <td className={cn('whitespace-nowrap px-4 py-2 text-right', retTone(rb.benchmark_ret))}>{signed(rb.benchmark_ret)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <p className="mt-4 font-mono text-[11px] text-muted-foreground">
            Standart sabit 3 yıllık timerange · getiriler TRY nominal, garanti performans değildir.
          </p>
        </>
      )}
    </MonitorPageShell>
  )
}

function ComparisonTable({ m, b }: { m: V2BacktestMetrics; b: V2BacktestMetrics }) {
  const rows: Array<{ label: string; s: string; bm: string; win: boolean }> = [
    { label: 'CAGR', s: pct(m.cagr), bm: pct(b.cagr), win: m.cagr > b.cagr },
    { label: 'Toplam Getiri', s: pct(m.total_return), bm: pct(b.total_return), win: m.total_return > b.total_return },
    { label: 'Volatilite', s: pct(m.vol_annual), bm: pct(b.vol_annual), win: m.vol_annual < b.vol_annual },
    { label: 'Sharpe', s: num(m.sharpe), bm: num(b.sharpe), win: m.sharpe > b.sharpe },
    { label: 'Maks. Düşüş', s: pct(m.max_drawdown), bm: pct(b.max_drawdown), win: m.max_drawdown > b.max_drawdown },
    { label: 'Kazanma Oranı', s: pct(m.win_rate), bm: pct(b.win_rate), win: m.win_rate > b.win_rate },
    { label: 'Alpha (yıllık)', s: pct(m.alpha_annual), bm: '—', win: (m.alpha_annual ?? 0) > 0 },
  ]
  return (
    <table className="w-full font-mono text-xs">
      <tbody>
        {rows.map((r) => (
          <tr key={r.label} className="border-b border-border/50 last:border-0">
            <td className="px-4 py-2 text-muted-foreground">{r.label}</td>
            <td className={cn('px-4 py-2 text-right font-semibold tabular-nums', r.win ? 'text-pos' : 'text-foreground')}>{r.s}</td>
            <td className="px-4 py-2 text-right tabular-nums text-muted-foreground">{r.bm}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
