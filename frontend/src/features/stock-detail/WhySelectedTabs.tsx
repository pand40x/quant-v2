import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

import { FScoreIcon } from '@/components/AlgorithmIcon'
import PlainNarrative from './PlainNarrative'
import TechnicalDetailTab from './TechnicalDetailTab'
import FScoreTab from './FScoreTab'
import type { SignalRow } from '@/lib/api'

export default function WhySelectedTabs({ signal }: { signal: SignalRow }) {
  return (
    <Tabs defaultValue="plain">
      <TabsList>
        <TabsTrigger value="plain">📖 Niye Seçildi</TabsTrigger>
        <TabsTrigger value="technical">📊 Detaylar</TabsTrigger>
        <TabsTrigger value="performance" disabled>
          📈 Geçmiş (yakında)
        </TabsTrigger>
        <TabsTrigger value="fscore" className="inline-flex items-center gap-1.5">
          <FScoreIcon size={14} className="text-pos-soft" />
          Bilanço Sağlığı
        </TabsTrigger>
      </TabsList>
      <TabsContent value="plain" className="mt-4">
        <PlainNarrative signal={signal} />
      </TabsContent>
      <TabsContent value="technical" className="mt-4">
        <TechnicalDetailTab signal={signal} />
      </TabsContent>
      <TabsContent value="performance" className="mt-4">
        <div className="rounded border border-border bg-card p-4 text-xs text-muted-foreground">
          Phase 5.5+ — gelecek sürüm. Walk-forward per-algoritma getiri grafiği.
        </div>
      </TabsContent>
      <TabsContent value="fscore" className="mt-4">
        <FScoreTab signal={signal} />
      </TabsContent>
    </Tabs>
  )
}
