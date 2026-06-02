import { createFileRoute } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'

import { fetchDataHealth } from '@/lib/api'
import { MonitorPageShell } from '@/components/MonitorChrome'
import { cn } from '@/lib/format'

export const Route = createFileRoute('/veri-sagligi')({
  component: () => <DataHealthPage />,
})

const STATUS_TR: Record<string, string> = {
  green: 'Sağlıklı',
  amber: 'Dikkat',
  red: 'Sorun',
  skipped: 'Uygulanmaz',
  unknown: 'Bilinmiyor',
}

function tone(s: string): string {
  if (s === 'green') return 'text-pos border-pos/30 bg-pos/10'
  if (s === 'amber') return 'text-warn border-warn/30 bg-warn/10'
  if (s === 'red') return 'text-neg border-neg/30 bg-neg/10'
  return 'text-muted-foreground border-border bg-muted/20'
}
function dot(s: string): string {
  if (s === 'green') return 'bg-pos'
  if (s === 'amber') return 'bg-warn'
  if (s === 'red') return 'bg-neg'
  return 'bg-muted-foreground'
}

function DataHealthPage() {
  const { data, isLoading, isError, refetch, isFetching } = useQuery({
    queryKey: ['health-data'],
    queryFn: fetchDataHealth,
    staleTime: 30_000,
  })
  return (
    <MonitorPageShell>
      <div className="mb-5 flex items-start justify-between gap-4">
        <div>
          <h1 className="font-mono text-2xl font-bold tracking-wider text-foreground">Veri Sağlığı</h1>
          <p className="mt-1 max-w-2xl text-sm text-muted-foreground">
            Girdi/çıktı kaynaklarının varlık, kapsam, tazelik, PIT damgası ve çapraz-doğrulama
            sağlığı. Genel durum = en kötü girdi kaynağı. Salt-okunur.
          </p>
        </div>
        <button
          type="button"
          onClick={() => refetch()}
          disabled={isFetching}
          className="shrink-0 rounded border border-border bg-card px-3 py-1.5 font-mono text-[11px] text-muted-foreground transition-colors hover:bg-muted disabled:opacity-50"
        >
          {isFetching ? 'yenileniyor…' : '↻ Yenile'}
        </button>
      </div>

      {isLoading && <div className="font-mono text-xs text-muted-foreground">yükleniyor…</div>}
      {isError && <div className="font-mono text-xs text-neg-soft">Veri sağlığı raporu yüklenemedi.</div>}

      {data && (
        <>
          <div className={cn('mb-5 inline-flex flex-wrap items-center gap-3 rounded-lg border px-4 py-3', tone(data.overall))}>
            <span className={cn('h-3 w-3 rounded-full', dot(data.overall))} />
            <span className="font-mono text-lg font-bold uppercase tracking-wide">
              {STATUS_TR[data.overall] ?? data.overall}
            </span>
            <span className="font-mono text-xs opacity-80">
              · {data.scoring_universe_n} hisse ·{' '}
              {Object.entries(data.counts)
                .filter(([, v]) => v)
                .map(([k, v]) => `${v} ${STATUS_TR[k] ?? k}`)
                .join(' · ')}
            </span>
          </div>

          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {data.sources.map((s) => (
              <div key={s.source_id} className="rounded-lg border border-border bg-card p-3">
                <div className="mb-2 flex items-center justify-between gap-2">
                  <span className="flex items-center gap-2 font-mono text-sm font-semibold text-foreground">
                    <span className={cn('h-2 w-2 shrink-0 rounded-full', dot(s.status))} />
                    {s.name_tr}
                  </span>
                  <span className={cn('shrink-0 rounded border px-1.5 py-0.5 font-mono text-[10px]', tone(s.status))}>
                    {STATUS_TR[s.status] ?? s.status}
                  </span>
                </div>
                <div className="space-y-0.5 font-mono text-[11px] text-muted-foreground">
                  <div>
                    Kapsam:{' '}
                    {s.coverage_pct !== null
                      ? `%${Math.round(s.coverage_pct * 100)} (${s.present_n}/${s.expected_n})`
                      : '—'}
                  </div>
                  <div>Güncelleme: {s.last_updated ?? '—'}</div>
                </div>
                {s.findings.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {s.findings.map((f) => (
                      <span
                        key={f.check_id}
                        title={f.summary_tr}
                        className={cn('rounded border px-1.5 py-0.5 font-mono text-[10px]', tone(f.status))}
                      >
                        {f.check_id}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </>
      )}
    </MonitorPageShell>
  )
}
