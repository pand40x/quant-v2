import { createFileRoute } from '@tanstack/react-router'

import { AlgorithmIcon, algorithmColor } from '@/components/AlgorithmIcon'
import { useAlgorithms } from '@/hooks/useAlgorithms'
import { cn } from '@/lib/format'

export const Route = createFileRoute('/algorithms')({
  component: () => <AlgorithmsPage />,
})

export function AlgorithmsPage({ embedded = false }: { embedded?: boolean } = {}) {
  const { data, isLoading, isError } = useAlgorithms()

  return (
    <div className={embedded ? 'py-2' : 'px-6 py-6'}>
      {!embedded && (
        <>
          <h1 className="mb-2 font-mono text-2xl font-bold tracking-wider text-foreground">
            Algoritma Kütüphanesi
          </h1>
          <p className="mb-6 max-w-2xl text-sm text-muted-foreground">
            BIST100 Quant Scanner çalışan algoritma kataloğunu, sinyale etkisini ve referanslarını
            tek yerde açıklar. Sektöre özgü kalite skorları yalnızca uygun sembollerde anlamlıdır;
            momentum ve trend tabanlı skorlar evren geneli karşılaştırma üretir.
          </p>
        </>
      )}

      {isLoading && <div className="text-xs text-muted-foreground">loading...</div>}
      {isError && <div className="text-xs text-neg-soft">Algoritma listesi yüklenemedi.</div>}

      {data && (
        <div className="grid gap-4 lg:grid-cols-2">
          {data.algorithms.map((a) => (
            <div key={a.slug} className="rounded border border-border bg-card p-4">
              <div className="mb-2 flex items-start justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <span
                    className={cn(
                      'flex h-9 w-9 items-center justify-center rounded border border-border bg-background',
                      algorithmColor(a.slug)
                    )}
                  >
                    <AlgorithmIcon slug={a.slug} size={20} withTitle={false} />
                  </span>
                  <h2 className="font-mono text-base font-semibold tracking-wider text-foreground">
                    {a.name}
                  </h2>
                </div>
                <span className="shrink-0 rounded bg-accent/10 px-2 py-0.5 font-mono text-[10px] uppercase text-accent">
                  {a.category}
                </span>
              </div>
              <p className="mb-3 text-xs leading-relaxed text-muted-foreground">{a.description}</p>
              <div className="border-t border-border pt-2 font-mono text-[10px]">
                <div className="text-muted-foreground">
                  <strong className="text-foreground">Bilimsel Referans:</strong> {a.reference}
                </div>
                <div className="mt-1 text-muted-foreground">
                  <strong className="text-foreground">Parametreler:</strong>{' '}
                  {Object.entries(a.params)
                    .map(([k, v]) => `${k}=${v}`)
                    .join(' · ')}
                </div>
                <div className="mt-1 text-muted-foreground">
                  <strong className="text-foreground">Versiyon:</strong> {a.version}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
