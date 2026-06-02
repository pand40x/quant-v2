import { createFileRoute } from '@tanstack/react-router'

import { MonitorPage } from './monitor'

/**
 * / — anasayfa Monitor sayfasını render eder. /monitor URL'i de hâlâ
 * çalışır (aynı component). Eski dashboard /legacy'ye taşındı.
 */
export const Route = createFileRoute('/')({
  component: MonitorPage,
})
