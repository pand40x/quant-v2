import { useEffect, useMemo, useState } from 'react'
import { createFileRoute, Link } from '@tanstack/react-router'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  type SortingState,
  useReactTable,
} from '@tanstack/react-table'
import { X, ChevronDown } from 'lucide-react'

import {
  fetchPicks,
  fetchPicksTrack,
  fetchQuotes,
  fetchStockHistory,
  type SignalRow,
  type Label,
  type TrackAggregate,
  type TrackDataMaturity,
  type TrackRecommendation,
} from '@/lib/api'
import SignalHealthBadge from '@/features/dashboard/SignalHealthBadge'
import { trackAndCheckDeteriorating } from '@/lib/health-sticky'
import { useAllSignals } from '@/hooks/useScanner'
import { useWatchlist } from '@/hooks/useWatchlist'
import { formatPct, formatNumber, formatTryAmount, cn } from '@/lib/format'
import { buildRecommendationTrace, type RecommendationTraceTone } from '@/lib/recommendation-trace'
import { vetoInfo, vetoBadgeClasses } from '@/lib/vetos'
import { AlgorithmIcon, algorithmColor } from '@/components/AlgorithmIcon'
import {
  labelSeverity,
  regimeDescriptor,
  formatReturnDisplay,
  returnTooltip,
  returnTone,
} from '@/lib/monitor-ui'
import { PageHero, PageHeroFooterItem, type HeroGlowTone } from '@/components/PageHero'

export const Route = createFileRoute('/monitor')({
  component: MonitorPage,
})

/* ───────────────────────────────────────────────────────────────────────────
   DOMAIN HELPERS
   ─────────────────────────────────────────────────────────────────────────── */

/* ───────────────────────────────────────────────────────────────────────────
   ALGO METADATA
   Each algo carries enough context for the sidebar to answer two
   questions a quant reader actually asks:
     1. "Score N means what for this stock?"  → `plain.{good,neutral,bad}`
     2. "Why is this empty?"                  → `gates` + `fallbackMissingNote`
   Mirrors the legacy ScoreBreakdown gate logic so the UI can explain
   missing scores using the features dict the backend already writes
   into Signal.features.
   ─────────────────────────────────────────────────────────────────────────── */

type GateOp = '>' | '>=' | '<' | '<=' | '==' | 'true'

interface GateCheck {
  feature: string
  op: GateOp
  threshold?: number
  /** Plain-Turkish reason printed when this gate is the first failing one. */
  label: string
  format?: (v: number) => string
}

interface AlgoMeta {
  key: string
  label: string
  /** Renders verdict copy below the bar/chip when a score is present. */
  plain: { good: string; neutral: string; bad: string }
  /** Gates evaluated in order; first failing gate text surfaces under
   * the row when the algo did not produce a score. */
  gates: GateCheck[]
  /** Fallback line when no gate failed but score is still missing — typical
   * cause is upstream data unavailable for this symbol. */
  fallbackMissingNote: string
  /** Limits where the algo applies; outside the gated sector the chip
   * is hidden rather than printed as "n/a". */
  sectorGate: SectorGate
}

const fmtPct = (v: number) => `${(v * 100).toFixed(1)}%`
const fmtNum = (v: number, digits = 2) => v.toFixed(digits)

// Production scoring algos — weights kept in sync with backend
// `pipeline/strategies/builtin.py` momentum_breakout.combiner_weights.
const PROD_WEIGHTS: Record<string, number> = {
  momentum: 0.305,
  trend_leaders: 0.22,
  fifty_two_week: 0.175,
  sector_rotation_short: 0.175,
  mean_rev: 0.02,
  momentum_acceleration: 0.07,
  short_momentum_3_1: 0.02,
  relative_breakout_vs_index: 0.015,
}

/** 3-letter algo badges used in the tower card algo chip row. Mirrors
 * the legacy PickCard convention so users moving from /BUGÜN to /monitor
 * recognize the same vocabulary. */
const ALGO_BADGE_LABELS: Record<string, string> = {
  momentum: 'MOM',
  trend_leaders: 'TRE',
  fifty_two_week: 'FIF',
  sector_rotation_short: 'SRS',
  momentum_acceleration: 'ACC',
  mean_rev: 'MR',
  short_momentum_3_1: 'SM3',
  relative_breakout_vs_index: 'RBI',
  volume_breakout: 'VOL',
  vol_filter: 'LOW',
  fscore: 'F',
  bank_fscore: 'BNK',
  insurance_fscore: 'SİG',
  analyst: 'ANL',
  low_risk_momentum: 'LRM',
  quality_value_momentum: 'QUA',
}

/** Build a plain-Turkish narrative from a pick's feature dict, mirroring
 * the legacy PickCard buildNarrative. Surfaces the strongest qualitative
 * read (trend strength, RSI extreme, volatility, balance-sheet) so the
 * card answers "why is this here" without a click. */
function buildPickNarrative(pick: SignalRow): string {
  const features = (pick.features ?? {}) as Record<string, number | undefined>
  const parts: string[] = []
  const rsi = features.rsi
  const atrPct = features.atr_pct
  const mom = features.mom_12_1
  const fscore = features.fscore

  if (mom !== undefined && mom > 0.2) {
    parts.push(`Yıllık +%${(mom * 100).toFixed(0)} trend`)
  } else if (mom !== undefined && mom < -0.1) {
    parts.push(`Yıllık %${(mom * 100).toFixed(0)} (zayıf)`)
  }
  if (rsi !== undefined) {
    if (rsi < 35) parts.push(`aşırı satılmış (RSI ${rsi.toFixed(0)})`)
    else if (rsi > 70) parts.push(`aşırı alınmış (RSI ${rsi.toFixed(0)})`)
  }
  if (atrPct !== undefined && atrPct > 0.06) {
    parts.push(`yüksek oynaklık %${(atrPct * 100).toFixed(1)}`)
  }
  if (fscore !== undefined && fscore >= 7) {
    parts.push(`bilanço sağlam ${Math.round(fscore)}/9`)
  } else if (fscore !== undefined && fscore < 4) {
    parts.push(`bilanço zayıf ${Math.round(fscore)}/9`)
  }

  return parts.join(' · ')
}

const PROD_ALGOS: AlgoMeta[] = [
  {
    key: 'momentum',
    label: 'Momentum 12-1',
    sectorGate: null,
    fallbackMissingNote: 'Yeterli fiyat geçmişi yok (12+ ay gerekli)',
    gates: [],
    plain: {
      good: 'Trend sağlam — son 12 ayda emsallerinden güçlü.',
      neutral: 'Trend ortalama düzeyde.',
      bad: 'Trend zayıf — son 12 ayda emsallerinden geri kalmış.',
    },
  },
  {
    key: 'trend_leaders',
    label: 'Trend Liderleri',
    sectorGate: null,
    fallbackMissingNote: 'Trend lider kriterleri karşılanmadı',
    gates: [
      { feature: 'return_20d', op: '>', threshold: 0, label: '20-gün getiri pozitif değil', format: fmtPct },
      { feature: 'rs60', op: '>', threshold: 1.03, label: 'Endekse göre relatif güç yetersiz (RS60 ≤ 1.03)', format: fmtNum },
      { feature: 'ema50_slope', op: '>', threshold: 0.005, label: 'EMA50 yokuşu yeterince dik değil', format: fmtPct },
      { feature: 'avg_volume_tl', op: '>=', threshold: 50_000_000, label: 'Likidite eşiği altında (< 50M ₺)' },
    ],
    plain: {
      good: 'Trend lideri — endekse göre güçlü ve trend yapısı sağlıklı.',
      neutral: 'Trend yapısı orta; liderlik teyidi sınırlı.',
      bad: 'Trend liderliği zayıf veya relatif güç düşük.',
    },
  },
  {
    key: 'fifty_two_week',
    label: '52 Hafta Gücü',
    sectorGate: null,
    fallbackMissingNote: '52-hafta zirvesi yakınında değil',
    gates: [
      { feature: 'proximity_52w', op: '>=', threshold: 90, label: '52-hafta zirvesine uzak (yakınlık < %90)', format: (v) => `${fmtNum(v)}%` },
      { feature: 'return_20d', op: '>', threshold: 0, label: '20-gün getiri pozitif değil', format: fmtPct },
      { feature: 'rvol_5d', op: '>', threshold: 1.2, label: 'Relatif hacim yetersiz (RVOL ≤ 1.2)', format: fmtNum },
    ],
    plain: {
      good: '52 hafta zirvesine yakınlık güçlü; trend devamı teyitli.',
      neutral: '52 hafta gücü orta düzeyde.',
      bad: 'Zirveye uzak; trend gücü zayıf.',
    },
  },
  {
    key: 'sector_rotation_short',
    label: 'Sektör Rotasyonu',
    sectorGate: null,
    fallbackMissingNote: 'Sektör rotasyonu koşulları sağlanmadı',
    gates: [],
    plain: {
      good: 'Sektör güçlü dönüyor — hisse sektör içinde lider.',
      neutral: 'Sektör rotasyonu nötr.',
      bad: 'Sektör zayıf veya hisse sektör içinde geride.',
    },
  },
  {
    key: 'momentum_acceleration',
    label: 'Momentum Hızlanma',
    sectorGate: null,
    fallbackMissingNote: 'Momentum hızlanması tespit edilmedi',
    gates: [],
    plain: {
      good: 'Momentum hızlanıyor — yükseliş ivme kazanıyor.',
      neutral: 'Momentum ivmesi nötr.',
      bad: 'Momentum yavaşlıyor — ivme kaybı riski.',
    },
  },
  {
    key: 'mean_rev',
    label: 'Mean Reversion (RSI)',
    sectorGate: null,
    fallbackMissingNote: 'RSI/Z hesaplanamadı',
    gates: [],
    plain: {
      good: 'Aşırı satılmış — geri dönüş fırsatı.',
      neutral: 'Aşırı alım/satım sinyali yok.',
      bad: 'Aşırı alınmış — düzeltme riski.',
    },
  },
  {
    key: 'short_momentum_3_1',
    label: 'Kısa Vade Momentum',
    sectorGate: null,
    fallbackMissingNote: 'Kısa vadeli momentum verisi yok',
    gates: [],
    plain: {
      good: 'Son 3 ayda güçlü ivme — kısa vadeli trend sağlam.',
      neutral: 'Kısa vadeli momentum ortalama.',
      bad: 'Kısa vadeli momentum zayıf.',
    },
  },
  {
    key: 'relative_breakout_vs_index',
    label: 'Endekse Göre Kırılım',
    sectorGate: null,
    fallbackMissingNote: 'Endekse göre kırılım tespit edilmedi',
    gates: [],
    plain: {
      good: 'Endeksten bağımsız güçlü kırılım — rotasyon lideri.',
      neutral: 'Endekse göre kırılım nötr.',
      bad: 'Endekse göre zayıf — genel piyasa arkasında.',
    },
  },
]

type SectorGate = 'bank' | 'insurance' | 'non-bank-non-insurance' | null

const OBS_ALGOS: AlgoMeta[] = [
  {
    key: 'fscore',
    label: 'Piotroski F',
    sectorGate: 'non-bank-non-insurance',
    fallbackMissingNote: 'Fundamental veri (bilanço, gelir tablosu) eksik',
    gates: [],
    plain: {
      good: 'Bilanço sağlam — Piotroski kalite eşiğinin üstünde.',
      neutral: 'Bilanço ortalama.',
      bad: 'Bilanço zayıf — temel göstergeler olumsuz.',
    },
  },
  {
    key: 'bank_fscore',
    label: 'Bank F-Score',
    sectorGate: 'bank',
    fallbackMissingNote: 'BDDK CAR/NPL verisi yok',
    gates: [],
    plain: {
      good: 'Banka kalitesi yüksek — sermaye güçlü, kârlılık iyileşiyor.',
      neutral: 'Banka kalitesi orta — sermaye yeterli ama büyüme tartışmalı.',
      bad: 'Banka kalitesi zayıf — sermaye gergin, daralma var.',
    },
  },
  {
    key: 'insurance_fscore',
    label: 'Insurance F',
    sectorGate: 'insurance',
    fallbackMissingNote: 'Sigorta sektörü fundamental verisi eksik',
    gates: [],
    plain: {
      good: 'Sigorta kalitesi yüksek — sermaye yeterliği güçlü.',
      neutral: 'Sigorta kalitesi orta — sermaye yeterli.',
      bad: 'Sigorta kalitesi zayıf — solvency riski.',
    },
  },
  {
    key: 'analyst',
    label: 'Analist',
    sectorGate: null,
    fallbackMissingNote: 'Analist kaplaması yok',
    gates: [],
    plain: {
      good: 'Analistler güçlü potansiyel görüyor.',
      neutral: 'Analist konsensüsü karışık.',
      bad: 'Analistler temkinli — fiyat hedefi düşük.',
    },
  },
  {
    key: 'mean_rev',
    label: 'Mean Rev (RSI+Z)',
    sectorGate: null,
    fallbackMissingNote: 'RSI/Z-skoru hesaplanamadı',
    gates: [],
    plain: {
      good: 'Aşırı satılmış — kısa vadeli geri dönüş fırsatı.',
      neutral: 'Aşırı alım/satım sinyali yok.',
      bad: 'Aşırı alınmış — kısa vadeli düzeltme riski.',
    },
  },
  {
    key: 'vol_filter',
    label: 'Düşük Vol (ATR)',
    sectorGate: null,
    fallbackMissingNote: 'ATR hesaplanamadı',
    gates: [],
    plain: {
      good: 'Düşük oynaklık — pozisyon güvenle boyutlandırılabilir.',
      neutral: 'Normal oynaklık.',
      bad: 'Yüksek oynaklık — küçük pozisyon önerilir.',
    },
  },
  {
    key: 'fifty_two_week',
    label: '52H Zirve',
    sectorGate: null,
    fallbackMissingNote: '52-hafta zirvesi yakınında değil',
    gates: [
      { feature: 'proximity_52w', op: '>=', threshold: 90, label: '52-hafta zirvesine uzak (yakınlık < %90)', format: (v) => `${fmtNum(v)}%` },
      { feature: 'return_20d', op: '>', threshold: 0, label: '20-gün getiri pozitif değil', format: fmtPct },
      { feature: 'rvol_5d', op: '>', threshold: 1.2, label: 'Relatif hacim yetersiz (RVOL ≤ 1.2)', format: fmtNum },
    ],
    plain: {
      good: '52 hafta zirvesine yakınlık güçlü; trend devamı teyitli.',
      neutral: '52 hafta gücü orta düzeyde.',
      bad: 'Zirveye uzak; trend gücü zayıf.',
    },
  },
  {
    key: 'low_risk_momentum',
    label: 'Düşük Risk Mom',
    sectorGate: null,
    fallbackMissingNote: 'Risk-ayarlı momentum kriterleri karşılanmadı',
    gates: [
      { feature: 'return_20d', op: '>', threshold: 0.015, label: '20-gün getiri eşik altı (< %1.5)', format: fmtPct },
      { feature: 'atr_pct', op: '<', threshold: 4.5, label: 'Oynaklık çok yüksek (ATR ≥ %4.5)', format: (v) => `${fmtNum(v)}%` },
      { feature: 'r2_log_price', op: '>', threshold: 0.5, label: 'Trend kalitesi düşük (R² ≤ 0.50)', format: fmtNum },
    ],
    plain: {
      good: 'Momentum risk başına verimli; oynaklık kontrollü.',
      neutral: 'Risk-ayarlı momentum orta.',
      bad: 'Momentum, oynaklık/drawdown riskine göre zayıf.',
    },
  },
  {
    key: 'quality_value_momentum',
    label: 'Kalite-Değer-Mom',
    sectorGate: null,
    fallbackMissingNote: 'Kalite-değer-momentum kriterleri karşılanmadı',
    gates: [
      { feature: 'pe', op: '<=', threshold: 50, label: 'Değerleme gergin (PE > 50)', format: fmtNum },
      { feature: 'pe', op: '>', threshold: 0, label: 'Negatif kazanç (PE ≤ 0)', format: fmtNum },
      { feature: 'rs60', op: '>', threshold: 0.95, label: 'Endekse göre zayıf (RS60 ≤ 0.95)', format: fmtNum },
    ],
    plain: {
      good: 'Kalite, değer ve momentum birlikte destekliyor.',
      neutral: 'Faktör karışımı orta düzeyde.',
      bad: 'Kalite/değer/momentum karışımı zayıf.',
    },
  },
]

function isObsRelevantForSector(gate: SectorGate, sector: string | null | undefined): boolean {
  if (gate === null) return true
  const s = (sector ?? '').toLowerCase()
  if (gate === 'bank') return s === 'banka'
  if (gate === 'insurance') return s === 'sigorta'
  if (gate === 'non-bank-non-insurance') return s !== 'banka' && s !== 'sigorta'
  return true
}

/** Maps a numeric score to one of three verdict tiers — keeps copy choice
 * stable across the production waterfall and the diagnostic rows. */
function scoreVerdict(score: number): 'good' | 'neutral' | 'bad' {
  if (score >= 65) return 'good'
  if (score >= 40) return 'neutral'
  return 'bad'
}

/** Returns the first failing gate as plain Turkish, including the current
 * feature value so the user sees what specifically blocked the algo from
 * scoring (e.g. "Relatif hacim yetersiz (RVOL ≤ 1.2) · şu an: 1.05"). */
function firstFailingGate(
  features: Record<string, unknown>,
  gates: GateCheck[],
): string | null {
  for (const gate of gates) {
    const raw = features[gate.feature]
    if (raw === undefined || raw === null) return `${gate.label} (veri yok)`
    if (gate.op === 'true') {
      if (!raw) return gate.label
      continue
    }
    const v = typeof raw === 'number' ? raw : Number(raw)
    if (!Number.isFinite(v)) return `${gate.label} (sayı değil)`
    if (gate.threshold === undefined) continue
    let passed = false
    switch (gate.op) {
      case '>':
        passed = v > gate.threshold
        break
      case '>=':
        passed = v >= gate.threshold
        break
      case '<':
        passed = v < gate.threshold
        break
      case '<=':
        passed = v <= gate.threshold
        break
      case '==':
        passed = v === gate.threshold
        break
    }
    if (!passed) {
      const formatted = gate.format ? gate.format(v) : fmtNum(v)
      return `${gate.label} · şu an: ${formatted}`
    }
  }
  return null
}

/** Pulls the right plain-text line for a row: verdict copy if the algo
 * scored, gate-fail explanation if it didn't, then the fallback hint. */
function rowExplanation(
  meta: AlgoMeta,
  raw: number | null,
  features: Record<string, unknown>,
): { text: string; tone: 'good' | 'neutral' | 'bad' | 'missing' } {
  if (raw !== null && Number.isFinite(raw)) {
    const verdict = scoreVerdict(raw)
    return { text: meta.plain[verdict], tone: verdict }
  }
  const gateText = meta.gates.length > 0 ? firstFailingGate(features, meta.gates) : null
  return {
    text: gateText ?? meta.fallbackMissingNote,
    tone: 'missing',
  }
}

function regimeSeverity(
  score: number,
  total: number,
): { tone: string; chip: string; word: string; hint: string } {
  if (total === 0) {
    return {
      tone: 'text-muted-foreground',
      chip: 'border-border bg-muted/20 text-muted-foreground',
      word: 'Veri yok',
      hint: 'Snapshot henüz hazır değil.',
    }
  }
  const ratio = score / total
  if (ratio >= 0.6)
    return {
      tone: 'text-pos',
      chip: 'border-pos/40 bg-pos/10 text-pos',
      word: 'Güçlü',
      hint: 'Pazar geniş tabanlı alım sinyali üretiyor (≥%60). Adaylara dikkat.',
    }
  if (ratio >= 0.35)
    return {
      tone: 'text-pos-soft',
      chip: 'border-pos/30 bg-pos-soft/15 text-pos',
      word: 'Yapıcı',
      hint: 'Olumlu sinyal yoğunluğu (35-60%). Seçici uzun pozisyon mümkün.',
    }
  if (ratio >= 0.2)
    return {
      tone: 'text-warn',
      chip: 'border-warn/40 bg-warn/10 text-warn',
      word: 'Temkinli',
      hint: 'Sınırlı sinyal yoğunluğu (20-35%). Risk azalt, kaliteye odaklan.',
    }
  return {
    tone: 'text-neg',
    chip: 'border-neg/30 bg-neg/10 text-neg',
    word: 'Defansif',
    hint: 'Alım sinyali yoğunluğu düşük (<20%). Pazar pasif — agresif giriş yapma.',
  }
}

function formatComputeTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  return d.toLocaleString('tr-TR', {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'Europe/Istanbul',
  })
}

/* ───────────────────────────────────────────────────────────────────────────
   ROOT COMPONENT
   ─────────────────────────────────────────────────────────────────────────── */

export function MonitorPage() {
  // 12 primary picks → fills the 4-column grid (3 rows × 4 cards) cleanly,
  // and 3-col layout (4 rows × 3 cards) too. Picks limit is purely a
  // display choice — the backend ranking algo doesn't change.
  const picksQ = useQuery({ queryKey: ['monitor:picks', 12], queryFn: () => fetchPicks(12) })
  // slim=true: monitor sadece aggregate + latest_snapshot kullanır; backend
  // 23K pick row'unu ve stop-loss audit'ini atlar, response 7.5MB → ~5KB.
  // /track sayfası ayrı query key ile full payload alır.
  const trackQ = useQuery({
    queryKey: ['monitor:track', 30, 'slim', 12],
    queryFn: () => fetchPicksTrack(30, { slim: true, topN: 12 }),
  })
  const latestRecommendationsQ = useQuery({
    queryKey: ['monitor:track', 30, 'slim', 'latest', 12],
    queryFn: () => fetchPicksTrack(30, { slim: true, cohort: 'latest', topN: 12 }),
  })
  const [selectedSym, setSelectedSym] = useState<string | null>(null)

  // Live(ish) quotes for the shown picks → overlay intraday price + 1g change
  // onto the (daily) signal so the Signal Tower cards show a live price.
  // Falls back to the signal's daily values when the quote endpoint is down.
  const pickSymbols = useMemo(
    () => (picksQ.data?.picks ?? []).map((p) => p.symbol),
    [picksQ.data],
  )
  const quotesQ = useQuery({
    queryKey: ['monitor:quotes', pickSymbols],
    queryFn: () => fetchQuotes(pickSymbols),
    enabled: pickSymbols.length > 0,
    refetchInterval: 60_000,
    staleTime: 30_000,
  })
  const applyLive = (p: SignalRow): SignalRow => {
    const q = quotesQ.data?.[p.symbol]
    return q ? { ...p, last_price: q.price ?? p.last_price, return_1d: q.change_pct ?? p.return_1d } : p
  }

  const primaryPicks = (picksQ.data?.primary_picks ?? picksQ.data?.picks ?? []).map(applyLive)
  const supplementalPicks = picksQ.data?.supplemental_picks ?? []
  const summary = picksQ.data?.summary ?? null
  const allFromPicks = (picksQ.data?.picks ?? []).map(applyLive)
  const selected =
    allFromPicks.find((p) => p.symbol === selectedSym) ??
    primaryPicks[0] ??
    null

  // Role map joins /api/picks (primary + supplemental) with /api/scanner
  // (all symbols) so the unified Scanner Table can show a Rol chip per
  // row without duplicating the supplemental band as a separate section.
  const roleMap = useMemo(() => {
    const m = new Map<string, PickRole>()
    for (const p of primaryPicks) m.set(p.symbol, 'primary')
    for (const p of supplementalPicks) m.set(p.symbol, 'supplemental')
    return m
  }, [primaryPicks, supplementalPicks])

  // MarketPulse score: STRONG_BUY count weighted 1.0 + BUY weighted 0.5,
  // normalized vs n_total of latest snapshot. Educational proxy — gives a
  // single 0-100 "market opportunity density" number, mirroring how IPS
  // collapses many factors into one headline.
  const pulse = useMemo(() => {
    const snap = trackQ.data?.latest_snapshot
    if (!snap || snap.n_total === 0) {
      return {
        score: null as number | null,
        tone: 'text-muted-foreground',
        chip: 'border-border bg-muted/20 text-muted-foreground',
        word: '—',
        hint: 'Veri yok.',
        formula: '',
      }
    }
    const raw = snap.n_strong_buy * 1.0 + snap.n_buy * 0.5
    const score = Math.round((raw / snap.n_total) * 100)
    const sev = regimeSeverity(raw, snap.n_total)
    const formula = `${snap.n_total} sembolde ${snap.n_strong_buy} GÜÇLÜ AL + ${snap.n_buy} AL · ağırlıklı = ${raw.toFixed(1)} / ${snap.n_total} = %${score}`
    return {
      score,
      tone: sev.tone,
      chip: sev.chip,
      word: sev.word,
      hint: sev.hint,
      formula,
    }
  }, [trackQ.data])

  const isLoading = picksQ.isLoading || trackQ.isLoading
  const [primerOpen, setPrimerOpen] = useWelcomePrimer()

  return (
    <div className="min-h-[calc(100vh-120px)] bg-background text-foreground transition-colors">
      <div className="mx-auto w-full max-w-[1640px] px-4 pb-12 pt-6 sm:px-6">
        <div className="space-y-6">
          <MonitorHeader
            pulse={pulse}
            snapshot={trackQ.data?.latest_snapshot ?? null}
            computeAt={picksQ.data?.last_compute_at ?? null}
            primerOpen={primerOpen}
            onTogglePrimer={() => setPrimerOpen(!primerOpen)}
          />

          {/* Primer artık Signal Tower section header'ındaki butondan
              tetiklenir; sadece açıldığında render. */}
          <WelcomePrimer open={primerOpen} onClose={() => setPrimerOpen(false)} />
        </div>

        {isLoading && <div className="mt-6"><LoadingCard /></div>}
        {!isLoading && primaryPicks.length === 0 && <div className="mt-6"><EmptyCard /></div>}

        {!isLoading && primaryPicks.length > 0 && (
          <>
            {/* TWO-COLUMN MAIN AREA — picks list on left, sticky detail sidebar on right.
                Trimmed ~10% from the previous 520/600 split. */}
            <div className="mt-6 lg:grid lg:grid-cols-[minmax(0,1fr)_470px] lg:gap-6 xl:grid-cols-[minmax(0,1fr)_540px]">
              <div className="min-w-0 space-y-6">
                <SignalTower
                  picks={primaryPicks}
                  selectedSym={selected?.symbol ?? null}
                  onSelect={(sym) => setSelectedSym(sym)}
                />

                {summary && summary.sector_count > 0 && (
                  <SectorDistribution
                    distribution={summary.sector_distribution}
                    sectorCount={summary.sector_count}
                    primaryCount={summary.primary_count}
                  />
                )}

                <ScannerTableSection
                  onSelectSymbol={(sym) => setSelectedSym(sym)}
                  selectedSym={selected?.symbol ?? null}
                  roleMap={roleMap}
                  primaryCount={primaryPicks.length}
                  supplementalCount={supplementalPicks.length}
                />

                {/* Mobile-only: waterfall stacks below scanner table */}
                <div className="lg:hidden">
                  {selected ? <AlgoWaterfall pick={selected} /> : <DetailEmptyState />}
                </div>
              </div>

              {/* Desktop sidebar — sticky detail panel. No visible title
                  because the user explicitly doesn't want one, but we
                  still need a non-rendering spacer that mirrors the
                  SectionHeader on the left column so the first card on
                  each side lines up at the same y. Otherwise the sidebar
                  card floats 1 row higher than the tower grid.
                  No overflow / scrollbar: content flows naturally; if it
                  exceeds the viewport on tall picks the bottom is simply
                  beyond the sticky window (acceptable trade-off). */}
              <aside className="hidden lg:block">
                {/* Non-sticky baseline spacer (aligns first card top with
                    the sidebar content on initial page load). Sticky
                    wrapper aşağıda — kullanıcı scroll ettiğinde spacer
                    yukarıda kalır, AlgoWaterfall top-2 ile yapışır.
                    Bu sayede scrolling sırasında üstte gereksiz boşluk
                    oluşmuyor. */}
                <div
                  aria-hidden
                  className="mb-3 flex items-baseline border-b border-border/40 pb-1.5"
                >
                  <span className="invisible font-mono text-xs uppercase tracking-widest">·</span>
                </div>
                {/* Sticky + iç scroll — sidebar viewport'tan uzun olduğunda
                    kendi içinde kayar, sayfa scroll'unu etkilemez. Scrollbar
                    görseli gizli (scrollbar-hidden util), ama trackpad /
                    fare scroll çalışmaya devam eder. */}
                <div className="sticky top-2 max-h-[calc(100vh-1rem)] overflow-y-auto pr-1 scrollbar-hidden">
                  {selected ? (
                    <AlgoWaterfall key={selected.symbol} pick={selected} />
                  ) : (
                    <DetailEmptyState />
                  )}
                </div>
              </aside>
            </div>

            {/* Below the main grid — full-width sections */}
            <div className="mt-6 space-y-6">
              <LabelDistribution
                snapshot={trackQ.data?.latest_snapshot ?? null}
                aggregate={trackQ.data?.aggregate ?? null}
              />

              <RecommendationStocksWidget
                recommendations={latestRecommendationsQ.data?.recommendations ?? []}
                totalUnique={latestRecommendationsQ.data?.aggregate?.n_unique_symbols ?? null}
              />

              <RecommendationGainTrace
                days={trackQ.data?.days ?? 30}
                aggregate={trackQ.data?.aggregate ?? null}
                maturity={trackQ.data?.data_maturity ?? null}
              />

              <FooterStrip />
            </div>
          </>
        )}
      </div>
    </div>
  )
}

/* ───────────────────────────────────────────────────────────────────────────
   DETAIL EMPTY STATE — shown in sidebar when no pick is selected
   ─────────────────────────────────────────────────────────────────────────── */

function DetailEmptyState() {
  return (
    <div className="rounded-lg border border-dashed border-border bg-card/30 p-6 text-center">
      <div className="mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-full border border-border bg-background/50 text-base text-muted-foreground">
        ◐
      </div>
      <h3 className="font-mono text-xs font-semibold uppercase tracking-widest text-foreground/80">
        Bir aday seç
      </h3>
      <p className="mx-auto mt-2 max-w-[260px] font-mono text-[11px] leading-relaxed text-muted-foreground">
        Sol taraftaki <strong className="text-foreground/80">Signal Tower</strong> kartlarından
        veya alt taraftaki <strong className="text-foreground/80">tarama tablosu</strong>
        satırlarından birini seç. Algo waterfall, observability skorları ve veto detayları burada açılır.
      </p>
    </div>
  )
}

/* ───────────────────────────────────────────────────────────────────────────
   HEADER (MarketPulse + market snapshot + theme toggle)
   ─────────────────────────────────────────────────────────────────────────── */

interface HeaderProps {
  pulse: {
    score: number | null
    tone: string
    chip: string
    word: string
    hint: string
    formula: string
  }
  snapshot: {
    n_total: number
    n_strong_buy: number
    n_buy: number
    n_hold: number
    n_avoid: number
  } | null
  computeAt: string | null
  primerOpen: boolean
  onTogglePrimer: () => void
}

function MonitorHeader({
  pulse,
  snapshot,
  computeAt,
  primerOpen,
  onTogglePrimer,
}: HeaderProps) {
  return (
    <header className="space-y-4">
      {/* HERO: MarketPulse (gradient + glow) + Label Distribution donut */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1.4fr_1fr]">
        <MarketPulseHero pulse={pulse} snapshot={snapshot} computeAt={computeAt} />
        <LabelDistributionCard
          snapshot={snapshot}
          primerOpen={primerOpen}
          onTogglePrimer={onTogglePrimer}
        />
      </div>
    </header>
  )
}

/** MarketPulse hero — kompakt sol gauge + sağda editorial briefing.
 *  Gauge: küçük half-circle speedometer (200×120 viewBox) — accent visual,
 *  dominant değil. Sağ: eyebrow + 6xl skor + chip + hint. Editorial trader
 *  card hissi; gauge sentiment'i, sayı kesin değeri taşır. */
function MarketPulseHero({
  pulse,
  snapshot,
  computeAt,
}: {
  pulse: HeaderProps['pulse']
  snapshot: HeaderProps['snapshot']
  computeAt: HeaderProps['computeAt']
}) {
  const glow: HeroGlowTone =
    pulse.score === null
      ? 'neutral'
      : pulse.score >= 35
        ? 'pos'
        : pulse.score >= 20
          ? 'warn'
          : 'neg'

  return (
    <PageHero
      glow={glow}
      footer={
        <>
          <PageHeroFooterItem>compute · {formatComputeTime(computeAt)} IST</PageHeroFooterItem>
          <span className="text-border">|</span>
          <span>universe BIST100 + 232 mid-cap · ~{snapshot?.n_total ?? '320'}</span>
          <span className="text-border">|</span>
          <span>labels 50/40/30</span>
        </>
      }
    >
      <div className="flex items-center gap-1">
        <span className="font-mono text-[10px] uppercase tracking-[0.22em] text-muted-foreground/85">
          MarketPulse
        </span>
        <span
          className="ml-1 inline-flex h-3.5 w-3.5 cursor-help items-center justify-center rounded-full border border-border/70 text-[9px] text-muted-foreground/70 hover:border-accent hover:text-accent"
          title={pulse.formula + '\n\nEşikler: <20 Defansif · 20-35 Temkinli · 35-60 Yapıcı · ≥60 Güçlü'}
        >
          ?
        </span>
      </div>

      <div className="mt-3 flex items-center gap-5">
        {/* SOL: kompakt gauge — accent görsel, dominant değil */}
        <SentimentGauge score={pulse.score} word={pulse.word} />

        {/* SAĞ: editorial skor block + hint */}
        <div className="min-w-0 flex-1">
          <div className="flex items-end gap-3">
            <span
              className={cn(
                'font-mono text-6xl font-bold leading-[0.85] tracking-tighter tabular',
                pulse.tone,
              )}
            >
              {pulse.score ?? '—'}
            </span>
            <div className="flex flex-col gap-1 pb-1">
              <span className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground/75">
                / 100
              </span>
              <span
                className={cn(
                  'inline-flex items-center rounded-sm border px-1.5 py-0.5 font-mono text-[9.5px] font-semibold uppercase tracking-[0.2em]',
                  pulse.chip,
                )}
              >
                {pulse.word}
              </span>
            </div>
          </div>
          <p className="mt-3 max-w-md font-mono text-xs leading-relaxed text-foreground/85">
            {pulse.hint}
          </p>
        </div>
      </div>
    </PageHero>
  )
}

/** Compact half-circle speedometer — 4 colored zones, animated needle.
 *  No internal score overlay (skor parent kompozisyonda live ediyor).
 *  Needle base UP-pointing (transform-origin pivot'ta), rotation: 0%→-90°
 *  (LEFT), 50%→0° (UP), 100%→+90° (RIGHT) — naturel saat ibresi yönü. */
function SentimentGauge({ score, word }: { score: number | null; word: string }) {
  // Kompakt viewBox — 200×120, sol kolon accent boyutu
  const W = 200
  const H = 120
  const cx = W / 2
  const cy = H - 12
  const outerR = 88
  const innerR = 62
  const TAU = Math.PI

  const zones = [
    { from: 0,  to: 20,  color: 'hsl(var(--neg))',      label: 'DEFANSİF' },
    { from: 20, to: 35,  color: 'hsl(var(--warn))',     label: 'TEMKİNLİ' },
    { from: 35, to: 60,  color: 'hsl(var(--pos-soft))', label: 'YAPICI'   },
    { from: 60, to: 100, color: 'hsl(var(--pos))',      label: 'GÜÇLÜ'    },
  ]

  const pctToAngle = (p: number) => TAU * (1 - p / 100)
  const pointOnArc = (p: number, r: number) => {
    const a = pctToAngle(p)
    return { x: cx + r * Math.cos(a), y: cy - r * Math.sin(a) }
  }
  const arcAnnulus = (fromPct: number, toPct: number) => {
    const o1 = pointOnArc(fromPct, outerR)
    const o2 = pointOnArc(toPct, outerR)
    const i2 = pointOnArc(toPct, innerR)
    const i1 = pointOnArc(fromPct, innerR)
    return [
      `M ${o1.x.toFixed(2)} ${o1.y.toFixed(2)}`,
      `A ${outerR} ${outerR} 0 0 1 ${o2.x.toFixed(2)} ${o2.y.toFixed(2)}`,
      `L ${i2.x.toFixed(2)} ${i2.y.toFixed(2)}`,
      `A ${innerR} ${innerR} 0 0 0 ${i1.x.toFixed(2)} ${i1.y.toFixed(2)}`,
      'Z',
    ].join(' ')
  }

  const activeIdx =
    score === null
      ? -1
      : score >= 60
        ? 3
        : score >= 35
          ? 2
          : score >= 20
            ? 1
            : 0

  // FIX: needle base UP-pointing, naturel saat ibresi yönü.
  // 0% → LEFT (-90°), 50% → UP (0°), 100% → RIGHT (+90°)
  const needleRotDeg =
    score === null ? 0 : -90 + Math.max(0, Math.min(100, score)) * 1.8

  return (
    <div className="relative shrink-0" style={{ width: W }}>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="block w-full overflow-visible"
        preserveAspectRatio="xMidYMid meet"
        aria-label={`MarketPulse skoru ${score ?? 'belirsiz'} / 100, ${word}`}
        role="img"
      >
        {/* Background track */}
        <path d={arcAnnulus(0, 100)} fill="hsl(var(--border))" opacity={0.2} />

        {/* 4 zones */}
        {zones.map((z, i) => {
          const isActive = i === activeIdx
          return (
            <path
              key={z.label}
              d={arcAnnulus(z.from, z.to)}
              fill={z.color}
              opacity={isActive ? 0.95 : 0.3}
              style={{
                transition: 'opacity 350ms cubic-bezier(0.16, 1, 0.3, 1)',
                filter: isActive ? `drop-shadow(0 0 5px ${z.color})` : 'none',
              }}
            />
          )
        })}

        {/* Threshold tick marks — kısa çizgiler outer arc'ın hemen dışında */}
        {[20, 35, 60].map((p) => {
          const a = pctToAngle(p)
          const p1 = { x: cx + (outerR + 2) * Math.cos(a), y: cy - (outerR + 2) * Math.sin(a) }
          const p2 = { x: cx + (outerR + 7) * Math.cos(a), y: cy - (outerR + 7) * Math.sin(a) }
          return (
            <line
              key={p}
              x1={p1.x}
              y1={p1.y}
              x2={p2.x}
              y2={p2.y}
              stroke="hsl(var(--muted-foreground))"
              strokeWidth={1.2}
              strokeLinecap="round"
              opacity={0.5}
            />
          )
        })}

        {/* Needle — base UP-pointing, rotate per score */}
        {score !== null && (
          <g
            style={{
              transform: `rotate(${needleRotDeg}deg)`,
              transformOrigin: `${cx}px ${cy}px`,
              transition: 'transform 700ms cubic-bezier(0.16, 1, 0.3, 1)',
            }}
          >
            {/* Shadow */}
            <line
              x1={cx}
              y1={cy}
              x2={cx}
              y2={cy - outerR - 3}
              stroke="hsl(var(--background))"
              strokeWidth={4}
              strokeLinecap="round"
              opacity={0.8}
            />
            {/* Main needle */}
            <line
              x1={cx}
              y1={cy}
              x2={cx}
              y2={cy - outerR - 3}
              stroke="hsl(var(--foreground))"
              strokeWidth={2}
              strokeLinecap="round"
            />
            {/* Tip dot — tier-renkli pulse */}
            <circle
              cx={cx}
              cy={cy - outerR - 3}
              r={4}
              fill={activeIdx >= 0 ? zones[activeIdx].color : 'hsl(var(--foreground))'}
              className="animate-pulse"
              style={{
                filter: `drop-shadow(0 0 4px ${activeIdx >= 0 ? zones[activeIdx].color : 'hsl(var(--foreground))'})`,
              }}
            />
          </g>
        )}

        {/* Pivot */}
        <circle cx={cx} cy={cy} r={7} fill="hsl(var(--card))" stroke="hsl(var(--border))" strokeWidth={1.5} />
        <circle cx={cx} cy={cy} r={3} fill="hsl(var(--foreground))" opacity={0.85} />
      </svg>
    </div>
  )
}

/** Label distribution — Apple Activity Rings idiomu.
 *  4 concentric SVG ring (outer → inner = STRONG / BUY / HOLD / AVOID),
 *  her ring'in dolu kısmı o tier'ın toplam içindeki payını encode eder.
 *  Track halkası muted-gray, progress halkası tier-rengi. Merkez: toplam.
 *  Sağda 4 satır legend (tıklanabilir/focusable, cross-hover'lı). Hover'da
 *  active ring kalınlaşır + glow, inactive ring'ler 0.35 opaklığa düşer. */
function LabelDistributionCard({
  snapshot,
  primerOpen,
  onTogglePrimer,
}: {
  snapshot: HeaderProps['snapshot']
  primerOpen: boolean
  onTogglePrimer: () => void
}) {
  const [hovered, setHovered] = useState<Label | null>(null)

  if (!snapshot || snapshot.n_total === 0) {
    return (
      <PageHero glow="neutral">
        <div className="font-mono text-[10px] uppercase tracking-[0.22em] text-muted-foreground/85">
          Etiket Dağılımı
        </div>
        <p className="mt-4 font-mono text-xs text-muted-foreground">
          Snapshot henüz hazır değil.
        </p>
      </PageHero>
    )
  }

  const total = snapshot.n_total
  // Ring sırası: dış → iç = en pozitif → en negatif. Renkler tasarım
  // sistemindeki semantic token'lar (pos/pos-soft/warn/neg) — raw hex yok.
  const rings: Array<{
    label: Label
    count: number
    tr: string
    stroke: string // CSS var ref — Apple Activity Rings tarzı saturated
    text: string
    dot: string
    track: string
  }> = [
    { label: 'STRONG_BUY', count: snapshot.n_strong_buy, tr: 'GÜÇLÜ AL', stroke: 'hsl(var(--pos))',      text: 'text-pos',      dot: 'bg-pos',      track: 'hsl(var(--pos) / 0.12)' },
    { label: 'BUY',        count: snapshot.n_buy,        tr: 'AL',       stroke: 'hsl(var(--pos-soft))', text: 'text-pos-soft', dot: 'bg-pos-soft', track: 'hsl(var(--pos-soft) / 0.12)' },
    { label: 'HOLD',       count: snapshot.n_hold,       tr: 'TUT',      stroke: 'hsl(var(--warn))',     text: 'text-warn',     dot: 'bg-warn',     track: 'hsl(var(--warn) / 0.12)' },
    { label: 'AVOID',      count: snapshot.n_avoid,      tr: 'UZAK DUR', stroke: 'hsl(var(--neg))',      text: 'text-neg',      dot: 'bg-neg',      track: 'hsl(var(--neg) / 0.12)' },
  ]

  return (
    <PageHero
      glow="neutral"
      footer={
        <button
          type="button"
          onClick={onTogglePrimer}
          className={cn(
            'group inline-flex items-center gap-1.5 font-mono text-[10.5px] uppercase tracking-[0.15em] transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-accent rounded',
            primerOpen
              ? 'text-accent'
              : 'text-muted-foreground hover:text-foreground',
          )}
          title="Sayfa rehberini aç/kapat"
        >
          <span className="transition-transform group-hover:translate-x-px">→</span>
          sayıları nasıl okunur
        </button>
      }
    >
      {/* HEADER — eyebrow + dominant context */}
      <div className="flex items-baseline justify-between gap-3">
        <span className="font-mono text-[10px] uppercase tracking-[0.22em] text-muted-foreground/85">
          Etiket Dağılımı
        </span>
        <span className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground/65">
          n = {total}
        </span>
      </div>

      {/* BODY — rings (left) + legend (right) */}
      <div className="mt-3 flex items-center gap-5">
        <ActivityRings
          rings={rings}
          total={total}
          hovered={hovered}
          onHover={setHovered}
        />

        {/* LEGEND — tabular, focusable, cross-hover with rings */}
        <ul
          className="min-w-0 flex-1 space-y-1.5"
          onMouseLeave={() => setHovered(null)}
        >
          {rings.map((r) => {
            const pct = total > 0 ? (r.count / total) * 100 : 0
            const isHover = hovered === r.label
            const dimmed = hovered !== null && !isHover
            return (
              <li key={r.label}>
                <button
                  type="button"
                  onMouseEnter={() => setHovered(r.label)}
                  onFocus={() => setHovered(r.label)}
                  onBlur={() => setHovered(null)}
                  className={cn(
                    'group flex w-full cursor-default items-center gap-2.5 rounded px-1.5 py-1 text-left font-mono transition-all duration-200 focus-visible:outline-none focus-visible:bg-foreground/[0.05]',
                    isHover && 'bg-foreground/[0.04]',
                    dimmed && 'opacity-50',
                  )}
                  title={`${r.tr} · ${r.count} sembol · %${pct.toFixed(1)}`}
                >
                  {/* Tier dot — same color as ring */}
                  <span
                    aria-hidden
                    className={cn(
                      'h-2 w-2 shrink-0 rounded-full transition-transform duration-200',
                      r.dot,
                      isHover && 'scale-150 ring-2 ring-foreground/15',
                    )}
                  />
                  <span
                    className={cn(
                      'min-w-0 flex-1 truncate text-[10.5px] uppercase tracking-widest transition-colors',
                      isHover ? r.text : 'text-foreground/80',
                    )}
                  >
                    {r.tr}
                  </span>
                  <span
                    className={cn(
                      'shrink-0 font-bold tabular text-sm transition-colors leading-none',
                      r.text,
                    )}
                  >
                    {r.count}
                  </span>
                  <span className="w-9 shrink-0 text-right tabular text-[10px] text-muted-foreground/75">
                    %{pct.toFixed(0)}
                  </span>
                </button>
              </li>
            )
          })}
        </ul>
      </div>
    </PageHero>
  )
}

/** 4-ring Apple Activity Rings — concentric, her ring tier-renkli, dolu
 *  yüzde tier'ın toplam içindeki payı. Hover state ring kalınlaştırır + glow. */
function ActivityRings({
  rings,
  total,
  hovered,
  onHover,
}: {
  rings: Array<{
    label: Label
    count: number
    stroke: string
    track: string
  }>
  total: number
  hovered: Label | null
  onHover: (l: Label | null) => void
}) {
  const size = 168
  const cx = size / 2
  const cy = size / 2
  // Outer→inner radii. Ring kalınlığı 9px, ring arası 5px gap.
  const radii = [72, 58, 44, 30]
  const baseStroke = 9
  const hoverStroke = 12
  const TWO_PI = 2 * Math.PI

  return (
    <div
      className="relative shrink-0"
      style={{ width: size, height: size }}
      onMouseLeave={() => onHover(null)}
    >
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        // Animation: rings render with -90° rotation (start from 12 o'clock)
        style={{ transform: 'rotate(-90deg)' }}
      >
        {rings.map((r, i) => {
          const radius = radii[i]
          const isHover = hovered === r.label
          const dimmed = hovered !== null && !isHover
          const stroke = isHover ? hoverStroke : baseStroke
          const circumference = TWO_PI * radius
          const pct = total > 0 ? r.count / total : 0
          const filled = circumference * pct
          const remaining = circumference - filled
          return (
            <g key={r.label} opacity={dimmed ? 0.35 : 1} style={{ transition: 'opacity 200ms ease' }}>
              {/* Track ring — full circle, tier-tinted background */}
              <circle
                cx={cx}
                cy={cy}
                r={radius}
                fill="none"
                stroke={r.track}
                strokeWidth={stroke}
              />
              {/* Progress ring — pct'nin yüzdesi kadar dolu, round caps */}
              {pct > 0 && (
                <circle
                  cx={cx}
                  cy={cy}
                  r={radius}
                  fill="none"
                  stroke={r.stroke}
                  strokeWidth={stroke}
                  strokeLinecap="round"
                  strokeDasharray={`${filled} ${remaining}`}
                  style={{
                    transition: 'stroke-width 200ms ease, filter 200ms ease',
                    filter: isHover ? `drop-shadow(0 0 6px ${r.stroke})` : 'none',
                    cursor: 'pointer',
                  }}
                  onMouseEnter={() => onHover(r.label)}
                />
              )}
              {/* Hit area — invisible thick stroke for easier hover */}
              <circle
                cx={cx}
                cy={cy}
                r={radius}
                fill="none"
                stroke="transparent"
                strokeWidth={16}
                style={{ cursor: 'pointer', pointerEvents: 'auto' }}
                onMouseEnter={() => onHover(r.label)}
              />
            </g>
          )
        })}
      </svg>
      {/* Center — total + sembol; hover'da focus tier'ın bilgisi */}
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
        <span className="font-mono text-[9px] uppercase tracking-[0.22em] text-muted-foreground/75">
          Toplam
        </span>
        <span className="mt-0.5 font-mono text-2xl font-bold leading-none tracking-tight tabular text-foreground">
          {total}
        </span>
        <span className="mt-0.5 font-mono text-[9px] uppercase tracking-wider text-muted-foreground/70">
          sembol
        </span>
      </div>
    </div>
  )
}

/* ───────────────────────────────────────────────────────────────────────────
   SIGNAL TOWER — top 12 picks as cards
   ─────────────────────────────────────────────────────────────────────────── */

function SignalTower({
  picks,
  selectedSym,
  onSelect,
}: {
  picks: SignalRow[]
  selectedSym: string | null
  onSelect: (sym: string) => void
}) {
  return (
    <section>
      <SectionHeader title="Signal Tower" />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {picks.map((p) => (
          <SignalCard
            key={p.symbol}
            pick={p}
            selected={p.symbol === selectedSym}
            onClick={() => onSelect(p.symbol)}
          />
        ))}
      </div>
      <div className="mt-4">
        <EarningsTrackCard />
      </div>
    </section>
  )
}

/* ───────────────────────────────────────────────────────────────────────────
   ÖNERI KAZANC IZI — recommendation earnings track card
   Fetches /api/picks/track with cohort=rolling|latest, renders headline
   avg_return, TRY notional gain, secondary stats, and a dual sparkline.
   ─────────────────────────────────────────────────────────────────────────── */

const NOTIONAL_KEY = 'bist-track-notional'
const NOTIONAL_PRESETS = [10_000, 50_000, 100_000]

function useNotional(): [number, (v: number) => void] {
  const [notional, setNotional] = useState<number>(() => {
    if (typeof window === 'undefined') return 10_000
    const stored = window.localStorage.getItem(NOTIONAL_KEY)
    const parsed = stored ? parseInt(stored, 10) : NaN
    return isNaN(parsed) ? 10_000 : parsed
  })
  const set = (v: number) => {
    window.localStorage.setItem(NOTIONAL_KEY, String(v))
    setNotional(v)
  }
  return [notional, set]
}

/** Inline dual-line sparkline rendered as plain SVG. Reuses the same
 * approach as Sparkline.tsx but draws two overlaid paths. */
function DualSparkline({
  strategy,
  bist,
  width = 200,
  height = 44,
}: {
  strategy: number[]
  bist: number[]
  width?: number
  height?: number
}) {
  if (strategy.length < 2) return null
  const pad = 2
  const inner = { w: width - pad * 2, h: height - pad * 2 }

  const toPoints = (vals: number[]) => {
    const min = Math.min(...vals)
    const max = Math.max(...vals)
    const range = max - min || 1
    return vals.map((v, i) => {
      const x = pad + (i / (vals.length - 1)) * inner.w
      const y = pad + inner.h - ((v - min) / range) * inner.h
      return [x, y] as [number, number]
    })
  }

  const pathD = (pts: [number, number][]) =>
    `M ${pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' L ')}`

  const sPts = toPoints(strategy)
  const bPts = bist.length >= 2 ? toPoints(bist) : null

  const sLast = strategy[strategy.length - 1]
  const sFirst = strategy[0]
  const sStroke = sLast >= sFirst ? '#22c55e' : '#ef4444'

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      aria-hidden="true"
      className="block"
    >
      {bPts && (
        <path
          d={pathD(bPts)}
          stroke="hsl(var(--muted-foreground))"
          strokeWidth="1"
          strokeDasharray="3 2"
          fill="none"
          opacity={0.5}
        />
      )}
      <path d={pathD(sPts)} stroke={sStroke} strokeWidth="1.5" fill="none" />
    </svg>
  )
}

function EarningsTrackCard() {
  const [cohort, setCohort] = useState<'rolling' | 'latest'>('rolling')
  const [notional, setNotional] = useNotional()

  const q = useQuery({
    // topN: 12 → track only the curated top-N recommendations (matches the
    // dashboard pick list), not every STRONG_BUY/BUY label (100+).
    queryKey: ['monitor:track', cohort, 30, 12],
    queryFn: () =>
      fetchPicksTrack(30, { cohort, slim: false, topN: 12 }),
    staleTime: 5 * 60_000,
  })

  const data = q.data
  const agg = data?.aggregate ?? null
  const maturity = data?.data_maturity
  const isWarming = !agg || maturity?.is_mature === false

  // Notional TRY calc
  const avgReturn = agg?.avg_return ?? 0
  const endValue = notional * (1 + avgReturn)
  const gain = endValue - notional

  // Sparkline values — normalise equity_curve to 1.0-based
  const equityCurveRaw = data?.equity_curve ?? []
  const bistCurveRaw = data?.bist_curve ?? []
  const toNorm = (pts: typeof equityCurveRaw) => {
    if (pts.length < 2) return pts.map((p) => p.value)
    const base = pts[0].value
    return pts.map((p) => (base !== 0 ? p.value / base : p.value))
  }
  const sCurve = toNorm(equityCurveRaw)
  const bCurve = toNorm(bistCurveRaw)

  const fmtTRY = (v: number) =>
    new Intl.NumberFormat('tr-TR', {
      minimumFractionDigits: 0,
      maximumFractionDigits: 0,
    }).format(Math.round(v))

  const excessPp =
    agg?.excess_vs_bist != null ? (agg.excess_vs_bist * 100).toFixed(1) : null
  const bistRetPct =
    agg?.avg_bist_return != null ? formatPct(agg.avg_bist_return) : '—'

  return (
    <div className="rounded-2xl border border-border bg-card p-4">
      {/* Header row */}
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-baseline gap-2">
          <h3 className="font-mono text-xs font-semibold uppercase tracking-widest text-foreground/90">
            Öneri Kazanç İzi
          </h3>
          {!isWarming && agg && (
            <span className="font-mono text-[10px] text-muted-foreground">
              {agg.n_unique_symbols ?? agg.n_with_return} sembol
            </span>
          )}
        </div>
        {/* Cohort toggle */}
        <div className="flex gap-1">
          {(
            [
              { key: 'latest', label: "Bugünün picks'i" },
              { key: 'rolling', label: 'Son 30g' },
            ] as const
          ).map(({ key, label }) => (
            <button
              key={key}
              onClick={() => setCohort(key)}
              className={cn(
                'rounded border px-2 py-0.5 font-mono text-[10px] transition-colors',
                cohort === key
                  ? 'border-foreground/30 bg-foreground/8 text-foreground'
                  : 'border-border text-muted-foreground hover:border-foreground/20 hover:text-foreground/70',
              )}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {q.isLoading && (
        <p className="font-mono text-[11px] text-muted-foreground">Veri çekiliyor…</p>
      )}

      {!q.isLoading && isWarming && (
        <div className="rounded border border-border/60 bg-muted/20 px-3 py-2.5 font-mono text-[11px] text-muted-foreground">
          Veriler birikiyor — sinyal geçmişi henüz yeterli değil. Sistem çalışmaya devam ettikçe
          bu kart dolacak.
          {maturity && !maturity.is_mature && maturity.days_of_history > 0 && (
            <span className="ml-1">
              ({maturity.days_of_history}/{maturity.maturity_threshold_days} gün)
            </span>
          )}
        </div>
      )}

      {!q.isLoading && !isWarming && agg && (
        <div className="space-y-3">
          {/* Headline + TRY notional */}
          <div className="flex flex-wrap items-start gap-4">
            <div>
              <div
                className={cn(
                  'font-mono text-3xl font-bold tabular leading-none',
                  returnTone(agg.avg_return),
                )}
              >
                {agg.avg_return != null ? formatReturnDisplay(agg.avg_return, 1) : '—'}
              </div>
              <div className="mt-0.5 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
                ortalama getiri
              </div>
            </div>

            <div className="rounded border border-border bg-background/50 px-3 py-1.5">
              {/* Notional row */}
              <div className="font-mono text-[11px] text-muted-foreground">
                ₺{fmtTRY(notional)} →{' '}
                <span className={cn('font-semibold', returnTone(agg.avg_return))}>
                  ₺{fmtTRY(endValue)}
                </span>
              </div>
              <div
                className={cn(
                  'font-mono text-xs font-bold tabular',
                  returnTone(agg.avg_return),
                )}
              >
                {gain >= 0 ? '+' : ''}₺{fmtTRY(gain)}
              </div>
              {/* Preset chips */}
              <div className="mt-1.5 flex gap-1">
                {NOTIONAL_PRESETS.map((p) => (
                  <button
                    key={p}
                    onClick={() => setNotional(p)}
                    className={cn(
                      'rounded border px-1.5 py-0.5 font-mono text-[9px] transition-colors',
                      notional === p
                        ? 'border-foreground/30 bg-foreground/8 text-foreground'
                        : 'border-border text-muted-foreground hover:border-foreground/20',
                    )}
                  >
                    ₺{p >= 1000 ? `${p / 1000}K` : p}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Secondary stats row */}
          <div className="flex flex-wrap items-center gap-3 font-mono text-[11px] text-muted-foreground">
            <span>
              BIST{' '}
              <span className="text-foreground/80">{bistRetPct}</span>
              {excessPp && (
                <span className={cn('ml-1', returnTone(agg.excess_vs_bist))}>
                  ({agg.excess_vs_bist! >= 0 ? '+' : ''}
                  {excessPp}pp)
                </span>
              )}
            </span>
            <span>·</span>
            <span>
              hit{' '}
              <span className={cn(returnTone(agg.hit_rate != null && agg.hit_rate > 0.5 ? 1 : -1))}>
                {agg.hit_rate != null ? fmtPct(agg.hit_rate) : '—'}
              </span>
            </span>
            {agg.bench_beat_rate != null && (
              <>
                <span>·</span>
                <span>
                  BIST üstü{' '}
                  <span className={returnTone(agg.bench_beat_rate > 0.5 ? 1 : -1)}>
                    {fmtPct(agg.bench_beat_rate)}
                  </span>
                </span>
              </>
            )}
          </div>

          {/* Sparkline overlay */}
          {sCurve.length >= 2 && (
            <div>
              <div className="overflow-hidden rounded border border-border/40 bg-background/30 px-2 py-1.5">
                <DualSparkline strategy={sCurve} bist={bCurve} width={320} height={44} />
                <div className="mt-1 flex gap-3 font-mono text-[9px] text-muted-foreground">
                  <span className="flex items-center gap-1">
                    <span className="inline-block h-0.5 w-4 bg-pos rounded" /> strateji
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="inline-block h-px w-4 bg-muted-foreground/50 rounded" style={{ backgroundImage: 'repeating-linear-gradient(to right, currentColor 0, currentColor 3px, transparent 3px, transparent 5px)' }} />
                    BIST
                  </span>
                </div>
              </div>
            </div>
          )}

          {/* Honesty label — REQUIRED */}
          <p className="font-mono text-[10px] leading-relaxed text-muted-foreground/60">
            kağıt üstünde · eşit ağırlık · sinyal gününden bugüne
          </p>
        </div>
      )}
    </div>
  )
}

type CardTint = {
  /** Kartın bg gradient'i — from-card via-card → directional tint. Kartın
   *  tamamına yumuşak bir yön karakteri verir, blur'lu blob yok. */
  bg: string
  /** Idle state border tint — yön rengi çok düşük doygunlukta. */
  border: string
  /** Selected state border tint — bir tık daha belirgin, yön rengi korunur. */
  borderSelected: string
}

/** Map daily return → kart yüzeyini kapsayan diagonal tint + border accent.
 *  4 magnitude bucket: <0.5% / 0.5-2% / 2-5% / ≥5%. Gradient yönü sağ-alttan
 *  yukarı doğru fade — kart üst kenarı temiz, alt köşede yumuşak yön tinti.
 *  Tailwind JIT için tüm class'lar statik literal. */
function tintFromReturn(r1d: number | null): CardTint {
  if (r1d === null || r1d === 0) {
    return {
      bg: 'bg-gradient-to-br from-card via-card to-card/60',
      border: 'border-border/60',
      borderSelected: 'border-foreground/25',
    }
  }
  const mag = Math.abs(r1d)
  const isPos = r1d > 0

  if (mag < 0.005) {
    return isPos
      ? {
          bg: 'bg-gradient-to-br from-card via-card to-pos/5',
          border: 'border-pos/15',
          borderSelected: 'border-pos/35',
        }
      : {
          bg: 'bg-gradient-to-br from-card via-card to-neg/5',
          border: 'border-neg/15',
          borderSelected: 'border-neg/35',
        }
  }
  if (mag < 0.02) {
    return isPos
      ? {
          bg: 'bg-gradient-to-br from-card via-card to-pos/10',
          border: 'border-pos/20',
          borderSelected: 'border-pos/40',
        }
      : {
          bg: 'bg-gradient-to-br from-card via-card to-neg/10',
          border: 'border-neg/20',
          borderSelected: 'border-neg/40',
        }
  }
  if (mag < 0.05) {
    return isPos
      ? {
          bg: 'bg-gradient-to-br from-card via-card to-pos/15',
          border: 'border-pos/25',
          borderSelected: 'border-pos/45',
        }
      : {
          bg: 'bg-gradient-to-br from-card via-card to-neg/15',
          border: 'border-neg/25',
          borderSelected: 'border-neg/45',
        }
  }
  return isPos
    ? {
        bg: 'bg-gradient-to-br from-card via-card to-pos/20',
        border: 'border-pos/30',
        borderSelected: 'border-pos/50',
      }
    : {
        bg: 'bg-gradient-to-br from-card via-card to-neg/20',
        border: 'border-neg/30',
        borderSelected: 'border-neg/50',
      }
}

function SignalCard({
  pick,
  selected,
  onClick,
}: {
  pick: SignalRow
  selected: boolean
  onClick: () => void
}) {
  const sev = labelSeverity(pick.label)

  const activeAlgos = Object.entries(pick.scores ?? {})
    .filter(([, v]) => v > 50)
    .sort((a, b) => b[1] - a[1])
    .map(([slug]) => ({ slug, label: ALGO_BADGE_LABELS[slug] ?? slug.slice(0, 3).toUpperCase() }))

  const narrative = buildPickNarrative(pick)

  // Kart yüzeyini kapsayan directional tint — diagonal gradient bg + border
  // accent. Blob/halo yok; tüm kart yumuşak bir yön karakteri kazanır.
  // Magnitude (1g getiri) tint yoğunluğunu (5/10/15/20%) belirler.
  const tint = tintFromReturn(pick.return_1d)

  return (
    <button
      onClick={onClick}
      className={cn(
        // Hover: subtle lift + shadow. Bg highlight kaldırıldı (gradient tint
        // ile çakışıyordu); shadow + border yeterli affordance veriyor.
        'group relative flex flex-col overflow-hidden rounded-2xl border p-4 text-left transition-all hover:-translate-y-px hover:shadow-[0_8px_24px_-16px_rgba(0,0,0,0.5)]',
        tint.bg,
        selected
          ? cn(tint.borderSelected, 'shadow-[0_8px_24px_-16px_rgba(0,0,0,0.5)]')
          : tint.border,
      )}
    >
      <div className="relative">
        {/* IDENTITY — emoji + symbol + sector (inline) · big score right.
            Eski "sector under symbol" + "/100 · label" subtitle silindi —
            kart sıkışsın, gereksiz tekrar yok (renk zaten label'ı kodluyor). */}
        <div className="flex items-start justify-between gap-3">
          <div className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-2 gap-y-1">
            <span aria-hidden className="text-base leading-none">
              {sev.emoji}
            </span>
            <Link
              to="/stocks/$symbol"
              params={{ symbol: pick.symbol }}
              onClick={(e) => e.stopPropagation()}
              className="truncate font-mono text-base font-bold tracking-wider text-foreground hover:text-accent"
            >
              {pick.symbol}
            </Link>
            {pick.sector && (
              <span className="truncate font-mono text-[10px] uppercase tracking-wide text-muted-foreground">
                {pick.sector}
              </span>
            )}
            {pick.health && <SignalHealthBadge health={pick.health} />}
          </div>
          <div className={cn('shrink-0 font-mono text-3xl font-bold tabular leading-none tracking-tight', sev.scoreText)}>
            {Math.round(pick.combined_score)}
          </div>
        </div>

        {/* PRICE + RETURNS — single tight row */}
        <div className="mt-3 flex items-baseline justify-between gap-2 font-mono">
          <div className="flex items-baseline gap-2">
            <span className="text-base font-semibold tabular text-foreground">
              ₺{formatNumber(pick.last_price, 2)}
            </span>
            <span
              className={cn('text-xs tabular', returnTone(pick.return_1d))}
              title={returnTooltip(pick.return_1d, '1g getiri')}
            >
              {formatReturnDisplay(pick.return_1d, 0)}
            </span>
          </div>
          <div className="flex items-baseline gap-2 leading-none">
            {pick.return_5d !== null && (
              <span
                className={cn('text-[10px] tabular', returnTone(pick.return_5d))}
                title={returnTooltip(pick.return_5d, '5g')}
              >
                5g {formatReturnDisplay(pick.return_5d, 0)}
              </span>
            )}
            {pick.return_1m !== null && (
              <span
                className={cn('text-[10px] tabular', returnTone(pick.return_1m))}
                title={returnTooltip(pick.return_1m, '1ay')}
              >
                1ay {formatReturnDisplay(pick.return_1m, 0)}
              </span>
            )}
          </div>
        </div>

        {/* DAILY PRICE BAR — önceki kapanış → mevcut, magnitude fill ile.
            Stop/hedef bar'ı sidebar'da zaten var; kart için günlük
            hareket daha hızlı tarama bilgisi. */}
        {pick.return_1d !== null && (
          <CardDailyPriceBar current={pick.last_price} return1d={pick.return_1d} />
        )}

        {/* SIZING (pay/risk) Signal Tower kartından kaldırıldı — Advisor
            sayfasındaki TicketCard'a taşındı. Signal Tower scan-amaçlı
            (ne durumda?), Advisor execution-amaçlı (ne yapayım?). */}

        {/* DETERIORATING CTA — sticky-3-day doğrulama (red=30+sticky=3, precision %60) */}
        {pick.health && trackAndCheckDeteriorating(pick.symbol, pick.health.label) && (
          <div className="mt-2 flex items-start gap-2 rounded border border-red-500/30 bg-red-500/10 px-2 py-1.5">
            <span className="mt-0.5 shrink-0 text-red-400 text-[11px]" aria-hidden>⚠</span>
            <p className="font-mono text-[10px] leading-snug text-red-300">
              Sağlık zayıf — pozisyonu kapat, BIST100 ETF'e park et.
            </p>
          </div>
        )}

        {/* CONTEXT — narrative + algo pills + veto chips */}
        {narrative && (
          <p className="mt-3 font-mono text-[10px] leading-snug text-muted-foreground line-clamp-2">
            {narrative}
          </p>
        )}

        {(activeAlgos.length > 0 || pick.veto_reasons.length > 0) && (
          <div className="mt-2.5 flex flex-wrap gap-1">
            {activeAlgos.map((a) => (
              <span
                key={a.slug}
                className={cn(
                  'inline-flex items-center gap-1 rounded-full bg-muted/40 px-2 py-0.5 font-mono text-[9px]',
                  algorithmColor(a.slug),
                )}
                title={`${a.slug} skoru > 50 — bu algo onayladı`}
              >
                <AlgorithmIcon slug={a.slug} size={10} withTitle={false} />
                {a.label}
              </span>
            ))}
            {pick.veto_reasons.slice(0, 2).map((v) => {
              const info = vetoInfo(v)
              return (
                <span
                  key={v}
                  className={cn(
                    'inline-flex items-center rounded-full px-2 py-0.5 font-mono text-[9px]',
                    vetoBadgeClasses(info.severity),
                  )}
                  title={info.title}
                >
                  ⚠ {info.label}
                </span>
              )
            })}
            {pick.veto_reasons.length > 2 && (
              <span className="font-mono text-[9px] text-muted-foreground">
                +{pick.veto_reasons.length - 2}
              </span>
            )}
          </div>
        )}

      </div>
    </button>
  )
}

/** Daily price bar for the tower card. Center marker = previous close
 * (derived from current / (1 + return_1d)), fill extends right (green)
 * or left (red) by magnitude relative to a ±5% scale. Quick scan: "ne
 * kadar hareket etti bugün?" */
function CardDailyPriceBar({
  current,
  return1d,
}: {
  current: number
  return1d: number
}) {
  const prev = current / (1 + return1d)
  const pct = return1d * 100
  const MAX_SCALE_PCT = 5 // ±5% bar range
  const magnitude = Math.min(Math.abs(pct), MAX_SCALE_PCT)
  const fillFrac = (magnitude / MAX_SCALE_PCT) * 50 // half-bar = 50%
  const up = return1d >= 0
  const fillLeft = up ? 50 : 50 - fillFrac
  const markerLeft = up ? 50 + fillFrac : 50 - fillFrac

  return (
    <div className="relative mt-3 space-y-2 py-3">
      {/* Fading divider lines (top + bottom) — kenarlara doğru incelen,
          açık gri ton. border-y solid çizgiden daha yumuşak. */}
      <span
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-muted-foreground/25 to-transparent"
      />
      <span
        aria-hidden
        className="pointer-events-none absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-transparent via-muted-foreground/25 to-transparent"
      />
      <div className="relative h-1.5 rounded-full bg-muted/30">
        {/* center marker — prev close */}
        <div
          className="absolute inset-y-[-2px] w-px bg-muted-foreground/60"
          style={{ left: '50%' }}
          title={`önceki kapanış ₺${formatNumber(prev, 2)}`}
        />
        {/* day move fill */}
        {return1d !== 0 && (
          <div
            className={cn('absolute h-full rounded-full', up ? 'bg-pos/50' : 'bg-neg/50')}
            style={{ left: `${fillLeft}%`, width: `${fillFrac}%` }}
          />
        )}
        {/* current marker */}
        <div
          className="absolute inset-y-[-3px] w-1 rounded-full bg-foreground ring-2 ring-card"
          style={{ left: `calc(${markerLeft}% - 2px)` }}
          title={`mevcut ₺${formatNumber(current, 2)}`}
        />
        {/* axis labels under bar */}
      </div>
      <div className="flex items-baseline justify-between font-mono text-[10px] tabular">
        <span className="text-muted-foreground">
          önceki <span className="text-foreground/80">₺{formatNumber(prev, 2)}</span>
        </span>
        <span
          className={up ? 'text-pos' : return1d < 0 ? 'text-neg' : 'text-muted-foreground'}
          title="±5% skala — daha büyük hareketler bar sınırında durur"
        >
          {formatReturnDisplay(return1d, 0)} bugün
        </span>
        <span className="text-muted-foreground">
          şimdi <span className="text-foreground/85">₺{formatNumber(current, 2)}</span>
        </span>
      </div>
    </div>
  )
}


/* ───────────────────────────────────────────────────────────────────────────
   ALGO WATERFALL — selected pick drill-down
   ─────────────────────────────────────────────────────────────────────────── */

/** Window scrolled past N px? rAF-throttled. AlgoWaterfall sticky'sinde
 *  hero + trade-setup'ı kompakt moda almak için kullanılıyor; viewport'a
 *  waterfall + diagnostik kartlarının sığması bu sayede mümkün. */
function useScrolledPast(threshold: number): boolean {
  const [past, setPast] = useState(false)
  useEffect(() => {
    let raf = 0
    const check = () => setPast(window.scrollY > threshold)
    const onScroll = () => {
      cancelAnimationFrame(raf)
      raf = requestAnimationFrame(check)
    }
    check()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      cancelAnimationFrame(raf)
      window.removeEventListener('scroll', onScroll)
    }
  }, [threshold])
  return past
}

function AlgoWaterfall({ pick }: { pick: SignalRow }) {
  // Kullanıcı sayfayı kaydırdığında üst kartlar (hero + trade-setup) compact
  // moda geçer / gizlenir; waterfall + diagnostik artık viewport'a sığar.
  const isCompact = useScrolledPast(180)
  const features = (pick.features ?? {}) as Record<string, unknown>

  const scoredCount = PROD_ALGOS.filter((a) =>
    Number.isFinite(pick.scores?.[a.key] ?? NaN),
  ).length

  const contribs = PROD_ALGOS.map((meta) => {
    const raw = pick.scores?.[meta.key]
    const has = raw !== undefined && raw !== null && Number.isFinite(raw)
    const weight = PROD_WEIGHTS[meta.key] ?? 0
    const expl = rowExplanation(meta, has ? (raw as number) : null, features)
    return {
      key: meta.key,
      label: meta.label,
      weight,
      raw: has ? (raw as number) : null,
      contribution: has ? (raw as number) * weight : 0,
      explanation: expl.text,
      explanationTone: expl.tone,
    }
  })

  const obsScores = OBS_ALGOS
    .filter((o) => isObsRelevantForSector(o.sectorGate, pick.sector))
    .map((meta) => {
      const raw = pick.scores?.[meta.key]
      const has = raw !== undefined && raw !== null && Number.isFinite(raw)
      const expl = rowExplanation(meta, has ? (raw as number) : null, features)
      return {
        key: meta.key,
        label: meta.label,
        raw: has ? (raw as number) : null,
        explanation: expl.text,
        explanationTone: expl.tone,
      }
    })

  const sev = labelSeverity(pick.label)
  const regimeDesc = regimeDescriptor(pick.regime)

  // Stop / take-profit derivations. Stop comes from the backend
  // (last_price − 2.5×ATR per `runner.py`); we surface the percent
  // distance + computed risk:reward so the user can sanity-check the
  // trade setup without leaving the sidebar.
  const stopPct =
    pick.stop_loss !== null && pick.last_price > 0
      ? (pick.stop_loss - pick.last_price) / pick.last_price
      : null
  const tpPct =
    pick.take_profit !== null && pick.last_price > 0
      ? (pick.take_profit - pick.last_price) / pick.last_price
      : null
  const riskReward =
    pick.stop_loss !== null && pick.take_profit !== null && pick.last_price > pick.stop_loss
      ? (pick.take_profit - pick.last_price) / (pick.last_price - pick.stop_loss)
      : null

  const heroGlow =
    pick.label === 'STRONG_BUY' || pick.label === 'BUY'
      ? 'bg-pos/25'
      : pick.label === 'HOLD'
        ? 'bg-warn/20'
        : 'bg-neg/20'

  return (
    <section className="motion-safe:animate-monitor-fade space-y-3">
      {/* HERO HEADER — full versiyon (compact moda scroll'da geçer).
          R:R compact'a taşınır, böylece trade setup gizlense bile
          kritik karar bilgisi bir bakışta görünür. */}
      {isCompact ? (
        <div className="rounded-xl border border-border bg-card px-3 py-2 transition-all">
          <Link
            to="/stocks/$symbol"
            params={{ symbol: pick.symbol }}
            className="flex items-center justify-between gap-3"
            title={`${pick.symbol} detay sayfasına git`}
          >
            <div className="flex min-w-0 items-baseline gap-2 font-mono">
              <span className="text-sm leading-none">{sev.emoji}</span>
              <span className="truncate text-sm font-bold tracking-wide text-foreground">
                {pick.symbol}
              </span>
              <span className="text-xs tabular text-foreground/85">
                ₺{formatNumber(pick.last_price, 2)}
              </span>
              {pick.return_1d !== null && (
                <span
                  className={cn('text-[11px] tabular', returnTone(pick.return_1d))}
                  title={returnTooltip(pick.return_1d, '1g')}
                >
                  {formatReturnDisplay(pick.return_1d)}
                </span>
              )}
              {riskReward !== null && (
                <span
                  className="text-[10px] tabular text-muted-foreground"
                  title="risk:reward — trade setup'ı yukarı kaydırarak gör"
                >
                  R:R {riskReward.toFixed(1)}
                </span>
              )}
            </div>
            <div
              className={cn(
                'shrink-0 font-mono text-2xl font-bold leading-none tracking-tight tabular',
                sev.scoreText,
              )}
            >
              {Math.round(pick.combined_score)}
            </div>
          </Link>
        </div>
      ) : (
      <div className="relative overflow-hidden rounded-2xl border border-border bg-gradient-to-br from-card via-card to-card/40 px-4 py-3 shadow-[0_4px_16px_-12px_rgba(0,0,0,0.4)]">
        <div
          aria-hidden
          className={cn(
            'pointer-events-none absolute -right-16 -top-16 h-52 w-52 rounded-full blur-3xl opacity-50',
            heroGlow,
          )}
        />
        {/* 2-ROW HERO: row 1 = identity + price + 1g · row 2 = 5g/1ay/pay
            (alt satırda hizalı, taşma kaynaklı tutarsızlık yok). */}
        <Link
          to="/stocks/$symbol"
          params={{ symbol: pick.symbol }}
          className="relative flex items-center justify-between gap-3 -m-1 p-1 rounded-lg transition-colors hover:bg-foreground/5"
          title={`${pick.symbol} detay sayfasına git`}
        >
          <div className="flex min-w-0 flex-1 flex-col gap-1 font-mono">
            {/* Row 1 — identity + price + 1g */}
            <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
              <span aria-hidden className="text-base leading-none">
                {sev.emoji}
              </span>
              <span className="text-base font-bold tracking-wide text-foreground">
                {pick.symbol}
              </span>
              {pick.sector && (
                <span className="text-[10px] uppercase tracking-widest text-muted-foreground">
                  {pick.sector}
                </span>
              )}
              <span
                className={cn(
                  'rounded-full border px-1.5 py-0 text-[10px] font-semibold uppercase tracking-wider',
                  regimeDesc.chip,
                )}
                title={regimeDesc.hint}
              >
                {regimeDesc.word}
              </span>
              <span className="ml-1 text-sm font-semibold tabular text-foreground">
                ₺{formatNumber(pick.last_price, 2)}
              </span>
              {pick.return_1d !== null && (
                <span
                  className={cn('text-[11px] tabular', returnTone(pick.return_1d))}
                  title={returnTooltip(pick.return_1d, '1g')}
                >
                  {formatReturnDisplay(pick.return_1d)}
                </span>
              )}
            </div>

            {/* Row 2 — multi-horizon returns + pay (her zaman alt satır,
                wrap-tutarsızlığı yok) */}
            {(pick.return_5d !== null ||
              pick.return_1m !== null ||
              (pick.suggested_allocation_pct != null && pick.suggested_allocation_pct > 0)) && (
              <div className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 text-[11px] tabular">
                {pick.return_5d !== null && (
                  <span
                    className={returnTone(pick.return_5d)}
                    title={returnTooltip(pick.return_5d, '5g')}
                  >
                    <span className="text-muted-foreground">5g</span>{' '}
                    {formatReturnDisplay(pick.return_5d)}
                  </span>
                )}
                {pick.return_1m !== null && (
                  <span
                    className={returnTone(pick.return_1m)}
                    title={returnTooltip(pick.return_1m, '1ay')}
                  >
                    <span className="text-muted-foreground">1ay</span>{' '}
                    {formatReturnDisplay(pick.return_1m)}
                  </span>
                )}
                {pick.suggested_allocation_pct != null &&
                  pick.suggested_allocation_pct > 0 && (
                    <span className="text-accent" title="Picks içi pay">
                      <span className="text-muted-foreground">pay</span>{' '}
                      {formatPct(pick.suggested_allocation_pct, false)}
                    </span>
                  )}
              </div>
            )}
          </div>
          <div
            className={cn(
              'shrink-0 font-mono text-5xl font-bold leading-none tracking-tight tabular',
              sev.scoreText,
            )}
          >
            {Math.round(pick.combined_score)}
          </div>
        </Link>
      </div>
      )}

      {/* TRADE SETUP — horizontal bar visualization (stop ● current ● hedef)
          plus R:R + exit reason. Hero card with subtle accent. Compact'ta
          gizlenir; R:R kompakt hero'ya taşındı, sayfayı yukarı kaydırınca
          full bar geri gelir. */}
      {!isCompact && (pick.stop_loss !== null || pick.take_profit !== null) && (
        <div className="rounded-2xl border border-border bg-card p-4">
          <div className="mb-2 flex items-baseline justify-between">
            <h3 className="font-mono text-[11px] uppercase tracking-widest text-foreground/90">
              Trade Setup
            </h3>
            <span
              className="font-mono text-[10px] text-muted-foreground"
              title="Stop = son fiyat − 2.5×ATR · take profit = simetrik hedef"
            >
              algo önerisi · 2.5×ATR
            </span>
          </div>
          <SidebarTradeSetupBar
            stop={pick.stop_loss}
            hedef={pick.take_profit}
            current={pick.last_price}
            stopPct={stopPct}
            tpPct={tpPct}
            riskReward={riskReward}
          />
          {pick.exit_reason && (
            <p className="mt-2 border-t border-border/30 pt-2 font-mono text-[10px] leading-snug text-muted-foreground">
              <span className="text-muted-foreground/90">çıkış sebebi: </span>
              <span className="text-foreground/85">{pick.exit_reason}</span>
            </p>
          )}
        </div>
      )}

      {/* PRODUCTION WATERFALL — own card */}
      <div className="rounded-2xl border border-border bg-card p-4">
        <div className="mb-2 flex items-baseline justify-between">
          <h3 className="font-mono text-[11px] uppercase tracking-widest text-foreground/90">
            Üretim Skoru · waterfall
          </h3>
          <span className="font-mono text-[10px] text-muted-foreground">
            {scoredCount}/{PROD_ALGOS.length} algo {scoredCount === PROD_ALGOS.length ? '· tam' : '· kısmi'}
          </span>
        </div>
        <div className="space-y-1.5">
          {contribs.map(({ key, ...rest }) => (
            <WaterfallRow key={key} {...rest} />
          ))}
        </div>
      </div>

      {/* DIAGNOSTIK — premium gauge satırları: tone-dot · label · gauge-bar
          · skor / açıklama satırı. Skoruna göre sıralanır (yüksek → düşük
          → veri yok); header'da pos/mid/neg/missing özet rozetleri. */}
      <ObsPanel obsScores={obsScores} />

      {/* VETOS — only when present */}
      {pick.veto_reasons.length > 0 && (
        <div className="rounded-2xl border border-warn/30 bg-warn/5 p-4">
          <h3 className="mb-2 font-mono text-[11px] uppercase tracking-widest text-warn">
            ⚠ Vetolar ({pick.veto_reasons.length}) · skor tavanları
          </h3>
          <ul className="space-y-1.5">
            {pick.veto_reasons.map((reason) => {
              const info = vetoInfo(reason)
              return (
                <li
                  key={reason}
                  className={cn(
                    'rounded-lg px-2 py-1.5 font-mono text-[11px] leading-snug',
                    vetoBadgeClasses(info.severity),
                  )}
                >
                  <div className="font-semibold">
                    {info.severity === 'danger' ? '🚨 ' : info.severity === 'warn' ? '⚠ ' : 'ℹ '}
                    {info.label}
                  </div>
                  <p className="mt-0.5 opacity-90">{info.title}</p>
                </li>
              )
            })}
          </ul>
        </div>
      )}

      {/* Footer CTA kaldırıldı — sidebar hero header tıklanabilir (Link),
          aynı işlevi görür. */}
    </section>
  )
}

/** Horizontal trade-setup bar for the sidebar — stop ●━━━●━━━━━━━━━━━●
 * hedef with markers, distance labels and R:R ratio. Larger and more
 * informative than the tower card version. */
function SidebarTradeSetupBar({
  stop,
  hedef,
  current,
  stopPct,
  tpPct,
  riskReward,
}: {
  stop: number | null
  hedef: number | null
  current: number
  stopPct: number | null
  tpPct: number | null
  riskReward: number | null
}) {
  const points = [current, ...(stop !== null ? [stop] : []), ...(hedef !== null ? [hedef] : [])]
  const min = Math.min(...points)
  const max = Math.max(...points)
  const padded = (max - min) * 0.08 || current * 0.02
  const lo = min - padded
  const hi = max + padded
  const range = hi - lo || 1
  const pct = (v: number) => ((v - lo) / range) * 100

  return (
    <div className="space-y-3">
      <div className="relative h-2.5 rounded-full bg-muted/30">
        {stop !== null && (
          <div
            className="absolute inset-y-0 rounded-l-full bg-neg/25"
            style={{
              left: `${pct(stop)}%`,
              width: `${Math.max(0, pct(current) - pct(stop))}%`,
            }}
          />
        )}
        {hedef !== null && (
          <div
            className="absolute inset-y-0 rounded-r-full bg-pos/25"
            style={{
              left: `${pct(current)}%`,
              width: `${Math.max(0, pct(hedef) - pct(current))}%`,
            }}
          />
        )}
        {stop !== null && (
          <div
            className="absolute inset-y-[-3px] w-0.5 rounded-full bg-neg"
            style={{ left: `${pct(stop)}%` }}
            title={`stop ${formatTryAmount(stop)}`}
          />
        )}
        <div
          className="absolute inset-y-[-5px] w-1.5 rounded-full bg-foreground ring-2 ring-card"
          style={{ left: `calc(${pct(current)}% - 3px)` }}
          title={`mevcut ${formatTryAmount(current)}`}
        />
        {hedef !== null && (
          <div
            className="absolute inset-y-[-3px] w-0.5 rounded-full bg-pos"
            style={{ left: `${pct(hedef)}%` }}
            title={`hedef ${formatTryAmount(hedef)}`}
          />
        )}
      </div>

      {/* Labels — stop · current · hedef row */}
      <div className="grid grid-cols-3 gap-2 text-center font-mono">
        <div>
          <div className="text-[9px] uppercase tracking-widest text-neg-soft">stop</div>
          <div className="mt-0.5 text-sm font-semibold tabular leading-none text-neg-soft">
            {stop !== null ? `₺${formatNumber(stop, 2)}` : '—'}
          </div>
          {stopPct !== null && (
            <div className="text-[10px] tabular text-neg-soft">{formatPct(stopPct)}</div>
          )}
        </div>
        <div>
          <div className="text-[9px] uppercase tracking-widest text-muted-foreground">mevcut</div>
          <div className="mt-0.5 text-sm font-semibold tabular leading-none text-foreground">
            ₺{formatNumber(current, 2)}
          </div>
          <div className="text-[10px] uppercase tracking-widest text-muted-foreground">
            son fiyat
          </div>
        </div>
        <div>
          <div className="text-[9px] uppercase tracking-widest text-pos">hedef</div>
          <div className="mt-0.5 text-sm font-semibold tabular leading-none text-pos">
            {hedef !== null ? `₺${formatNumber(hedef, 2)}` : '—'}
          </div>
          {tpPct !== null && (
            <div className="text-[10px] tabular text-pos">{formatPct(tpPct)}</div>
          )}
        </div>
      </div>

      {/* R:R + risk/reward % */}
      <div className="grid grid-cols-3 gap-2 border-t border-border/30 pt-2 text-center font-mono text-[10px]">
        <div>
          <span className="text-muted-foreground uppercase tracking-widest">R:R</span>
          <span
            className={cn(
              'ml-1.5 font-semibold tabular',
              riskReward === null
                ? 'text-muted-foreground'
                : riskReward >= 2
                  ? 'text-pos'
                  : riskReward >= 1
                    ? 'text-foreground/85'
                    : 'text-neg-soft',
            )}
            title="Risk-reward = (kâr-al − fiyat) / (fiyat − stop). ≥2 ideal."
          >
            {riskReward !== null ? `1 : ${riskReward.toFixed(2)}` : '—'}
          </span>
        </div>
        <div>
          <span className="text-muted-foreground uppercase tracking-widest">Risk</span>
          <span className="ml-1.5 font-semibold tabular text-neg-soft">
            {stopPct !== null ? formatPct(Math.abs(stopPct), false) : '—'}
          </span>
        </div>
        <div>
          <span className="text-muted-foreground uppercase tracking-widest">Ödül</span>
          <span className="ml-1.5 font-semibold tabular text-pos">
            {tpPct !== null ? formatPct(tpPct, false) : '—'}
          </span>
        </div>
      </div>
    </div>
  )
}

function WaterfallRow({
  label,
  weight,
  raw,
  contribution,
  explanation,
  explanationTone,
}: {
  label: string
  weight: number
  raw: number | null
  contribution: number
  explanation: string
  explanationTone: 'good' | 'neutral' | 'bad' | 'missing'
}) {
  const has = raw !== null
  const pct = Math.min(100, Math.max(0, has ? raw! : 0))
  return (
    <div>
      <div className="flex items-center gap-2">
        <span className="w-28 shrink-0 font-mono text-[11px] leading-tight text-muted-foreground">
          <span className="block truncate text-foreground/80">{label}</span>
          <span className="text-muted-foreground/80">%{Math.round(weight * 100)} ağırlık</span>
        </span>
        <div className="relative h-6 flex-1 overflow-hidden rounded-sm bg-muted/40">
          <div
            className={cn(
              'h-full transition-all duration-300',
              !has
                ? 'bg-muted-foreground/15'
                : pct >= 70
                  ? 'bg-pos/70'
                  : pct >= 50
                    ? 'bg-pos-soft/60'
                    : pct >= 30
                      ? 'bg-warn/50'
                      : 'bg-neg/40',
            )}
            style={{ width: `${has ? pct : 100}%` }}
          />
          <span className="absolute inset-y-0 left-2 flex items-center font-mono text-[11px] text-foreground/90">
            {has ? `${Math.round(raw!)} → +${Math.round(contribution)}` : 'veri yok · gate fail (×0)'}
          </span>
        </div>
      </div>
      <p
        className={cn(
          'mt-1 pl-[7.5rem] font-mono text-[11px] leading-snug',
          explanationToneClass(explanationTone),
        )}
      >
        → {explanation}
      </p>
    </div>
  )
}

/** Tailwind class for the verdict line under each algo row. Distinct from
 * the bar fill so eyes can scan colors as "narrative" (text) vs "magnitude"
 * (bar) without conflating them. */
function explanationToneClass(
  tone: 'good' | 'neutral' | 'bad' | 'missing',
): string {
  switch (tone) {
    case 'good':
      return 'text-pos/90'
    case 'neutral':
      return 'text-foreground/85'
    case 'bad':
      return 'text-neg-soft/90'
    case 'missing':
      return 'text-muted-foreground/90 italic'
  }
}

type ObsScoreRow = {
  key: string
  label: string
  raw: number | null
  explanation: string
  explanationTone: 'good' | 'neutral' | 'bad' | 'missing'
}

type ObsTone = 'pos' | 'mid' | 'neg' | 'missing'

function obsToneOf(raw: number | null): ObsTone {
  if (raw === null || !Number.isFinite(raw)) return 'missing'
  if (raw >= 65) return 'pos'
  if (raw >= 40) return 'mid'
  return 'neg'
}

/** Diagnostik panel — kompakt tek-satır gauge satırları.
 *  Üst rozet stripi kaldırıldı, header'a inline mini-stat olarak sıkıştırıldı
 *  (↑ pos · ◯ mid · ↓ neg · ◌ na). Her algo satırı tek line: dot · label ·
 *  gauge · score · → inline truncate explanation. Yükseklik 2-line yapıdan
 *  (~50px) → 1-line'a (~28px) düştü, açıklama görünür kalır. */
function ObsPanel({ obsScores }: { obsScores: ObsScoreRow[] }) {
  const sorted = useMemo(() => {
    const order: Record<ObsTone, number> = { pos: 0, mid: 1, neg: 2, missing: 3 }
    return [...obsScores].sort((a, b) => {
      const ta = obsToneOf(a.raw)
      const tb = obsToneOf(b.raw)
      if (ta !== tb) return order[ta] - order[tb]
      const ra = a.raw ?? -1
      const rb = b.raw ?? -1
      return rb - ra
    })
  }, [obsScores])

  const counts = useMemo(() => {
    const c = { pos: 0, mid: 0, neg: 0, missing: 0 }
    for (const o of obsScores) c[obsToneOf(o.raw)] += 1
    return c
  }, [obsScores])

  return (
    <div className="rounded-2xl border border-border bg-card p-3">
      {/* Header — eyebrow + inline tier sayıları (eski 4-badge stripi sıkıştırıldı) */}
      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <h3 className="font-mono text-[11px] uppercase tracking-widest text-foreground/90">
            Diagnostik
          </h3>
          <span className="font-mono text-[9px] uppercase tracking-wider text-muted-foreground/70">
            combined'a girmez
          </span>
        </div>
        {/* Inline tier counts — 4 mini chip stat */}
        <div className="flex items-center gap-2 font-mono text-[10px] tabular">
          <TierCount tone="pos" count={counts.pos} />
          <TierCount tone="mid" count={counts.mid} />
          <TierCount tone="neg" count={counts.neg} />
          <TierCount tone="missing" count={counts.missing} />
        </div>
      </div>
      <div className="space-y-0.5">
        {sorted.map((o) => (
          <ObsRow
            key={o.key}
            label={o.label}
            raw={o.raw}
            explanation={o.explanation}
            explanationTone={o.explanationTone}
          />
        ))}
      </div>
    </div>
  )
}

/** Inline tier count chip — header'da 4'lü mini-stat. */
function TierCount({ tone, count }: { tone: ObsTone; count: number }) {
  const isZero = count === 0
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 transition-opacity',
        isZero && 'opacity-40',
      )}
      title={`${count} algo · ${tone === 'pos' ? 'onay' : tone === 'mid' ? 'karışık' : tone === 'neg' ? 'zayıf' : 'veri yok'}`}
    >
      <span
        aria-hidden
        className={cn(
          'h-1.5 w-1.5 rounded-full',
          tone === 'pos' && 'bg-pos',
          tone === 'mid' && 'bg-foreground/45',
          tone === 'neg' && 'bg-neg',
          tone === 'missing' && 'border border-dashed border-muted-foreground/45 bg-transparent',
        )}
      />
      <span
        className={cn(
          'font-bold tabular leading-none',
          tone === 'pos' && 'text-pos',
          tone === 'mid' && 'text-foreground/85',
          tone === 'neg' && 'text-neg-soft',
          tone === 'missing' && 'text-muted-foreground/70',
        )}
      >
        {count}
      </span>
    </span>
  )
}

/** Compact single-row observability gauge.
 *  Layout: [dot] [LABEL fixed 5.5rem] [gauge w-20] [score 3rem] [→ explanation flex-1 truncate]
 *  Tüm bilgi tek satırda, ~28px high. Açıklama tooltip'te full + hover'da full opaklık. */
function ObsRow({
  label,
  raw,
  explanation,
  explanationTone,
}: {
  label: string
  raw: number | null
  explanation: string
  explanationTone: 'good' | 'neutral' | 'bad' | 'missing'
}) {
  const has = raw !== null && Number.isFinite(raw)
  const score = has ? Math.round(raw!) : null
  const tone = obsToneOf(raw)

  return (
    <div
      className={cn(
        'group flex items-center gap-2 rounded px-1.5 py-1 font-mono transition-colors hover:bg-foreground/[0.025]',
      )}
      title={has ? `${label} · ${score}/100\n${explanation}` : `${label} · veri yok\n${explanation}`}
    >
      {/* dot — tier-renkli */}
      <span
        aria-hidden
        className={cn(
          'h-1.5 w-1.5 shrink-0 rounded-full transition-transform group-hover:scale-125',
          tone === 'pos' && 'bg-pos',
          tone === 'mid' && 'bg-foreground/45',
          tone === 'neg' && 'bg-neg',
          tone === 'missing' && 'border border-dashed border-muted-foreground/40 bg-transparent',
        )}
      />
      {/* label — sabit genişlik, taşarsa truncate */}
      <span
        className={cn(
          'w-[5.5rem] shrink-0 truncate text-[10.5px] uppercase tracking-wider leading-none',
          tone === 'missing' ? 'text-muted-foreground/55' : 'text-foreground/85',
        )}
      >
        {label}
      </span>
      {/* gauge bar — fixed width, score-proportional */}
      <div className="relative h-1 w-20 shrink-0 overflow-hidden rounded-full bg-foreground/[0.06]">
        {has && (
          <div
            aria-hidden
            className={cn(
              'h-full rounded-full transition-all duration-300',
              tone === 'pos' && 'bg-pos group-hover:shadow-[0_0_6px_hsl(var(--pos)/0.55)]',
              tone === 'mid' && 'bg-foreground/55',
              tone === 'neg' && 'bg-neg group-hover:shadow-[0_0_6px_hsl(var(--neg)/0.55)]',
            )}
            style={{ width: `${Math.max(2, Math.min(100, score!))}%`, opacity: 0.85 }}
          />
        )}
      </div>
      {/* score + /100 suffix */}
      <span
        className={cn(
          'w-[3rem] shrink-0 text-right tabular leading-none',
          tone === 'pos' && 'text-pos',
          tone === 'mid' && 'text-foreground/85',
          tone === 'neg' && 'text-neg-soft',
          tone === 'missing' && 'text-muted-foreground/45',
        )}
      >
        <span className="text-xs font-bold">{has ? score : '—'}</span>
        {has && (
          <span className="ml-px text-[8.5px] text-muted-foreground/55">/100</span>
        )}
      </span>
      {/* explanation — inline truncate + custom CSS hover tooltip
          (native title delay olmadan instant açılır, premium styling). */}
      <span className="relative min-w-0 flex-1 leading-none">
        <span
          className={cn(
            'block truncate text-[10px] transition-opacity opacity-70 group-hover:opacity-100',
            explanationToneClass(explanationTone),
          )}
        >
          → {explanation}
        </span>
        {/* Tooltip — yukarı açılır, sidebar overflow'unda görünür kalır;
            row hover'unda anlık görünür, ObsPanel'in dış kenarına kadar
            uzanabilen max-width ile metin wrap olur. */}
        <span
          aria-hidden
          className={cn(
            'pointer-events-none absolute bottom-full left-0 mb-1.5 z-30',
            'invisible opacity-0 group-hover:visible group-hover:opacity-100',
            'whitespace-normal max-w-[260px] px-2.5 py-1.5',
            'rounded-md border border-border bg-card shadow-[0_8px_24px_-8px_rgba(0,0,0,0.6)]',
            'font-mono text-[10.5px] leading-snug text-foreground',
            'transition-opacity duration-150 ease-out',
          )}
        >
          {explanation}
        </span>
      </span>
    </div>
  )
}

/* ───────────────────────────────────────────────────────────────────────────
   LABEL DISTRIBUTION + AGGREGATE
   ─────────────────────────────────────────────────────────────────────────── */

function LabelDistribution({
  snapshot,
  aggregate,
}: {
  snapshot: {
    n_total: number
    n_strong_buy: number
    n_buy: number
    n_hold: number
    n_avoid: number
  } | null
  aggregate: {
    avg_return: number | null
    hit_rate: number | null
    excess_vs_bist: number | null
    n_with_return: number
  } | null
}) {
  const total = snapshot?.n_total ?? 0
  const buckets = snapshot
    ? [
        { label: 'STRONG_BUY' as const, n: snapshot.n_strong_buy, tone: 'bg-pos' },
        { label: 'BUY' as const, n: snapshot.n_buy, tone: 'bg-pos-soft' },
        { label: 'HOLD' as const, n: snapshot.n_hold, tone: 'bg-warn' },
        { label: 'AVOID' as const, n: snapshot.n_avoid, tone: 'bg-neg' },
      ]
    : []

  return (
    <section className="rounded-2xl border border-border bg-card p-5">
      <SectionHeader
        title="Label Distribution & 30g Performans"
        hint="latest snapshot · canlı sinyal hit-rate'i"
      />

      {snapshot && total > 0 ? (
        <div className="grid gap-5 lg:grid-cols-[1.4fr_1fr]">
          <div>
            {/* Stacked bar */}
            <div className="flex h-8 w-full overflow-hidden rounded border border-border">
              {buckets.map((b) => (
                <div
                  key={b.label}
                  className={cn('relative h-full', b.tone, 'transition-all')}
                  style={{ width: `${(b.n / total) * 100}%` }}
                  title={`${b.label}: ${b.n}`}
                />
              ))}
            </div>
            <div className="mt-2 grid grid-cols-4 gap-2 font-mono text-[11px] text-muted-foreground">
              {buckets.map((b) => (
                <div key={b.label} className="flex items-center gap-1.5">
                  <span className={cn('h-2 w-2 rounded-full', b.tone)} />
                  <span className="truncate">
                    {b.label} · <span className="tabular text-foreground">{b.n}</span>
                  </span>
                </div>
              ))}
            </div>
            <p className="mt-3 font-mono text-[11px] text-muted-foreground/80">
              link: toplam taranan {total} sembol · STRONG_BUY/BUY oranı = MarketPulse'un girdisi
            </p>
          </div>

          <div className="grid grid-cols-3 gap-2">
            <AggStat
              label="Hit Rate"
              value={aggregate?.hit_rate}
              kind="pct"
              tone={aggregate?.hit_rate != null && aggregate.hit_rate > 0.5 ? 'text-pos' : 'text-warn'}
            />
            <AggStat
              label="Avg Return"
              value={aggregate?.avg_return}
              kind="pct"
              tone={aggregate?.avg_return != null && aggregate.avg_return > 0 ? 'text-pos' : 'text-neg'}
            />
            <AggStat
              label="α vs BIST"
              value={aggregate?.excess_vs_bist}
              kind="pct"
              tone={
                aggregate?.excess_vs_bist != null && aggregate.excess_vs_bist > 0
                  ? 'text-pos'
                  : 'text-neg'
              }
            />
          </div>
        </div>
      ) : (
        <p className="font-mono text-xs text-muted-foreground">Snapshot verisi yok.</p>
      )}
    </section>
  )
}

function AggStat({
  label,
  value,
  kind,
  tone,
}: {
  label: string
  value: number | null | undefined
  kind: 'pct'
  tone: string
}) {
  const display = value === null || value === undefined ? '—' : formatPct(value)
  return (
    <div className="rounded border border-border bg-background/40 px-2.5 py-2">
      <div className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
        {label}
      </div>
      <div className={cn('mt-1 font-mono text-xl font-bold tabular', tone)}>
        {kind === 'pct' ? display : display}
      </div>
    </div>
  )
}

function RecommendationStocksWidget({
  recommendations,
  totalUnique,
}: {
  recommendations: TrackRecommendation[]
  totalUnique: number | null
}) {
  const rows = recommendations.slice(0, 12)
  const displayedTopN = Math.min(12, totalUnique ?? (recommendations.length || 12))
  return (
    <section className="rounded-2xl border border-border bg-card p-5">
      <SectionHeader
        title="Öneri Hisseleri"
        hint={`bugünün top-${displayedTopN} adayı · canlı fiyat + günlük değişim`}
        action={
          recommendations.length > rows.length ? (
            <span className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
              ilk {rows.length}/{recommendations.length}
            </span>
          ) : null
        }
      />

      {rows.length === 0 ? (
        <p className="font-mono text-xs text-muted-foreground">
          Henüz listelenecek ölçülebilir öneri hissesi yok.
        </p>
      ) : (
        <div className="overflow-hidden rounded-lg border border-border/70">
          <div className="hidden grid-cols-[1.1fr_0.9fr_0.9fr_0.9fr_0.7fr] border-b border-border/60 bg-background/35 px-3 py-2 font-mono text-[10px] uppercase tracking-widest text-muted-foreground md:grid">
            <span>Hisse</span>
            <span className="text-right">Canlı fiyat</span>
            <span className="text-right">Bugün</span>
            <span className="text-right">Sinyalden beri</span>
            <span className="text-right">Yaş</span>
          </div>
          <div className="divide-y divide-border/50">
            {rows.map((rec) => (
              <RecommendationStockRow key={`${rec.symbol}-${rec.date}`} rec={rec} />
            ))}
          </div>
        </div>
      )}
    </section>
  )
}

function RecommendationStockRow({ rec }: { rec: TrackRecommendation }) {
  const sev = labelSeverity(rec.label)
  return (
    <div className="grid gap-2 px-3 py-2.5 font-mono md:grid-cols-[1.1fr_0.9fr_0.9fr_0.9fr_0.7fr] md:items-center">
      <div className="flex min-w-0 items-center justify-between gap-3 md:block">
        <div className="flex min-w-0 items-center gap-2">
          <span className={cn('h-1.5 w-1.5 shrink-0 rounded-full', rec.return_since_signal != null && rec.return_since_signal >= 0 ? 'bg-pos' : 'bg-neg')} />
          <Link
            to="/stocks/$symbol"
            params={{ symbol: rec.symbol }}
            className="truncate font-semibold tracking-wider text-foreground hover:text-accent"
          >
            {rec.symbol}
          </Link>
          <span className={cn('rounded border px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-widest', sev.chip)}>
            {sev.tr}
          </span>
        </div>
        {rec.sector && (
          <span className="truncate text-[10px] uppercase tracking-wide text-muted-foreground md:mt-0.5 md:block">
            {rec.sector}
          </span>
        )}
      </div>

      <TraceListValue
        label="canlı"
        value={rec.current_price == null ? '-' : formatTryAmount(rec.current_price)}
        tone="text-foreground"
      />
      <TraceListValue
        label="bugün"
        value={rec.return_1d == null ? '-' : formatReturnDisplay(rec.return_1d)}
        tone={rec.return_1d == null ? 'text-muted-foreground' : returnTone(rec.return_1d)}
      />
      <TraceListValue
        label="iz"
        value={rec.return_since_signal == null ? '-' : formatReturnDisplay(rec.return_since_signal)}
        tone={rec.return_since_signal == null ? 'text-muted-foreground' : returnTone(rec.return_since_signal)}
      />
      <TraceListValue
        label="yaş"
        value={`${rec.age_days}g`}
        tone="text-muted-foreground"
      />
    </div>
  )
}

function TraceListValue({
  label,
  value,
  tone,
}: {
  label: string
  value: string
  tone: string
}) {
  return (
    <div className="flex items-baseline justify-between gap-2 md:block md:text-right">
      <span className="text-[10px] uppercase tracking-widest text-muted-foreground md:hidden">
        {label}
      </span>
      <span className={cn('text-sm font-semibold tabular md:text-xs', tone)}>
        {value}
      </span>
    </div>
  )
}

/* ───────────────────────────────────────────────────────────────────────────
   RECOMMENDATION GAIN TRACE — Codex challenger block
   ─────────────────────────────────────────────────────────────────────────── */

function RecommendationGainTrace({
  days,
  aggregate,
  maturity,
}: {
  days: number
  aggregate: TrackAggregate | null
  maturity: TrackDataMaturity | null
}) {
  const trace = useMemo(
    () => buildRecommendationTrace({ days, aggregate, data_maturity: maturity }),
    [days, aggregate, maturity],
  )
  const tone = traceTone(trace.tone)
  const edgeLeft = Math.min(100, Math.max(0, trace.edgeScore))
  const excess = aggregate?.excess_vs_bist ?? null
  const avgReturn = aggregate?.avg_return ?? null
  const avgBist = aggregate?.avg_bist_return ?? aggregate?.bist_period_return ?? null
  const maturityDays = maturity?.days_of_history ?? 0
  const maturityThreshold = maturity?.maturity_threshold_days ?? 7
  const trackedSymbols = aggregate?.n_unique_symbols ?? aggregate?.n_with_return ?? 0

  return (
    <section
      className={cn(
        'overflow-hidden rounded-2xl border bg-card p-5',
        tone.border,
      )}
    >
      <SectionHeader
        title="Codex Kazanç Raporu"
        hint="edge, olgunluk ve BIST farkı"
        action={
          <span
            className={cn(
              'inline-flex items-center rounded border px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-widest',
              tone.chip,
            )}
          >
            {tone.word}
          </span>
        }
      />

      <div className="grid gap-4 lg:grid-cols-[320px_minmax(0,1fr)]">
        <div className="relative min-h-[178px] overflow-hidden rounded-lg border border-border/70 bg-background/35 p-4">
          <div
            aria-hidden
            className={cn(
              'absolute inset-x-0 top-0 h-1',
              tone.rail,
            )}
          />
          <div className="font-mono text-[10px] uppercase tracking-[0.22em] text-muted-foreground">
            edge skoru
          </div>
          <div className="mt-2 flex items-end gap-3">
            <div className={cn('font-mono text-7xl font-bold leading-[0.82] tabular', tone.text)}>
              {trace.edgeScore}
            </div>
            <div className="pb-1 font-mono text-xs uppercase tracking-widest text-muted-foreground">
              /100
            </div>
          </div>
          <p className="mt-3 font-mono text-sm font-semibold uppercase tracking-wide text-foreground">
            {trace.verdict}
          </p>
          <p className="mt-1.5 font-mono text-[11px] leading-relaxed text-muted-foreground">
            {trace.subline}
          </p>
        </div>

        <div className="min-w-0 space-y-3">
          <div className="rounded-lg border border-border/70 bg-background/30 px-3 py-3">
            <div className="mb-2 flex items-baseline justify-between gap-3 font-mono">
              <span className="text-[10px] uppercase tracking-[0.22em] text-muted-foreground">
                kanıt şeridi
              </span>
              <span className="text-[10px] tabular text-muted-foreground">
                {days}g rolling · günlük top-12 izi · {trackedSymbols} tekil hisse
              </span>
            </div>
            <div className="relative h-9 rounded border border-border/70 bg-muted/20">
              <div
                aria-hidden
                className="absolute inset-y-0 left-0 rounded-l bg-neg/15"
                style={{ width: '34%' }}
              />
              <div
                aria-hidden
                className="absolute inset-y-0 left-[34%] bg-warn/12"
                style={{ width: '24%' }}
              />
              <div
                aria-hidden
                className="absolute inset-y-0 right-0 rounded-r bg-pos/15"
                style={{ width: '42%' }}
              />
              <div
                className={cn(
                  'absolute inset-y-[-4px] w-1 rounded-full ring-2 ring-card',
                  tone.marker,
                )}
                style={{ left: `calc(${edgeLeft}% - 2px)` }}
                title={`Edge ${trace.edgeScore}/100`}
              />
              <div className="absolute inset-0 grid grid-cols-3 items-center px-3 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
                <span>zayıf</span>
                <span className="text-center">karışık</span>
                <span className="text-right">güçlü</span>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-6">
            {trace.metrics.map((m) => (
              <TraceMetricTile key={m.label} metric={m} />
            ))}
          </div>

          <div className="grid grid-cols-3 gap-2">
            <TraceDeltaTile
              label="İz Getirisi"
              value={avgReturn}
              caption={`${aggregate?.n_with_return ?? 0} ölçülebilir hisse`}
            />
            <TraceDeltaTile
              label="BIST"
              value={avgBist}
              caption="aynı dönem ortalaması"
            />
            <TraceDeltaTile
              label="Alpha"
              value={excess}
              caption={excess != null && excess > 0 ? 'iz endeksi geçti' : 'endeks baskısı var'}
            />
          </div>

          <div className="rounded-lg border border-border/60 bg-background/25 px-3 py-2">
            <div className="mb-1.5 flex items-center justify-between font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
              <span>olgunluk termometresi</span>
              <span className="tabular">
                {maturityDays}/{maturityThreshold} gün
              </span>
            </div>
            <div className="h-1.5 overflow-hidden rounded-full bg-muted/50">
              <div
                className={cn('h-full rounded-full transition-all duration-500', tone.fill)}
                style={{ width: `${Math.max(3, trace.maturityPct * 100)}%` }}
              />
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

function TraceMetricTile({
  metric,
}: {
  metric: ReturnType<typeof buildRecommendationTrace>['metrics'][number]
}) {
  const tone =
    metric.tone === 'pos'
      ? 'text-pos'
      : metric.tone === 'neg'
        ? 'text-neg-soft'
        : metric.tone === 'mid'
          ? 'text-foreground/85'
          : 'text-muted-foreground'
  return (
    <div className="rounded border border-border/60 bg-background/35 px-2.5 py-2">
      <div className="font-mono text-[9px] uppercase tracking-widest text-muted-foreground">
        {metric.label}
      </div>
      <div className={cn('mt-1 font-mono text-lg font-bold leading-none tabular', tone)}>
        {metric.display}
      </div>
    </div>
  )
}

function TraceDeltaTile({
  label,
  value,
  caption,
}: {
  label: string
  value: number | null | undefined
  caption: string
}) {
  const tone =
    value == null
      ? 'text-muted-foreground'
      : value > 0
        ? 'text-pos'
        : value < 0
          ? 'text-neg-soft'
          : 'text-foreground/80'
  return (
    <div className="rounded border border-border/60 bg-background/25 px-3 py-2 font-mono">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-[10px] uppercase tracking-widest text-muted-foreground">
          {label}
        </span>
        <span className={cn('text-sm font-bold tabular', tone)}>
          {value == null ? '-' : formatPct(value)}
        </span>
      </div>
      <div className="mt-1 truncate text-[10px] text-muted-foreground/85">
        {caption}
      </div>
    </div>
  )
}

function traceTone(tone: RecommendationTraceTone) {
  switch (tone) {
    case 'strong':
      return {
        word: 'güçlü iz',
        text: 'text-pos',
        border: 'border-pos/35',
        chip: 'border-pos/40 bg-pos/10 text-pos',
        marker: 'bg-pos',
        fill: 'bg-pos',
        rail: 'bg-pos/70',
      }
    case 'watch':
      return {
        word: 'izle',
        text: 'text-warn',
        border: 'border-warn/30',
        chip: 'border-warn/40 bg-warn/10 text-warn',
        marker: 'bg-warn',
        fill: 'bg-warn',
        rail: 'bg-warn/70',
      }
    case 'weak':
      return {
        word: 'zayıf iz',
        text: 'text-neg-soft',
        border: 'border-neg/30',
        chip: 'border-neg/40 bg-neg/10 text-neg-soft',
        marker: 'bg-neg',
        fill: 'bg-neg',
        rail: 'bg-neg/70',
      }
    case 'warming':
      return {
        word: 'ısınıyor',
        text: 'text-accent',
        border: 'border-accent/30',
        chip: 'border-accent/40 bg-accent/10 text-accent',
        marker: 'bg-accent',
        fill: 'bg-accent',
        rail: 'bg-accent/70',
      }
    case 'empty':
      return {
        word: 'veri yok',
        text: 'text-muted-foreground',
        border: 'border-border',
        chip: 'border-border bg-muted/20 text-muted-foreground',
        marker: 'bg-muted-foreground',
        fill: 'bg-muted-foreground',
        rail: 'bg-muted-foreground/50',
      }
  }
}

/* ───────────────────────────────────────────────────────────────────────────
   FOOTER STRIP — strategy meta info
   ─────────────────────────────────────────────────────────────────────────── */

function FooterStrip() {
  return (
    <footer className="rounded-2xl border border-border/60 bg-card/40 px-4 py-3 font-mono text-[11px] leading-relaxed text-muted-foreground">
      <div className="flex flex-wrap gap-x-5 gap-y-1">
        <span>
          strategy ·{' '}
          <span className="text-foreground/80">momentum_breakout</span>
        </span>
        <span>
          combiner ·{' '}
          <span className="text-foreground/80">missing_as_zero</span>
        </span>
        <span>
          weights ·{' '}
          <span className="text-foreground/80">
            core 87.5% (mom 30.5 + tr 22 + 52w 17.5 + srs 17.5) + rally sleeve 12.5%
          </span>
        </span>
        <span>
          labels ·{' '}
          <span className="text-foreground/80">≥50 STRONG_BUY · ≥40 BUY · ≥30 HOLD</span>
        </span>
      </div>
      <div className="mt-1 italic text-muted-foreground/90">
        Eğitim amaçlıdır. Yatırım tavsiyesi değildir.
      </div>
    </footer>
  )
}

/* ───────────────────────────────────────────────────────────────────────────
   SHARED PIECES
   ─────────────────────────────────────────────────────────────────────────── */

function SectionHeader({
  title,
  hint,
  action,
}: {
  title: string
  hint?: string
  action?: React.ReactNode
}) {
  return (
    <div className="mb-3 flex flex-wrap items-baseline justify-between gap-3 border-b border-border/40 pb-1.5">
      <div className="flex items-baseline gap-3">
        <h2 className="font-mono text-xs font-semibold uppercase tracking-widest text-foreground/90">
          {title}
        </h2>
        {hint && (
          <span className="font-mono text-[11px] text-muted-foreground/90">{hint}</span>
        )}
      </div>
      {action}
    </div>
  )
}

function LoadingCard() {
  return (
    <div className="rounded-lg border border-border bg-card p-8 text-center font-mono text-xs text-muted-foreground">
      Veri çekiliyor…
    </div>
  )
}

function EmptyCard() {
  return (
    <div className="rounded-lg border border-border bg-card p-8 text-center font-mono text-xs text-muted-foreground">
      Bugün için pick bulunamadı. Compute job henüz çalışmamış olabilir.
    </div>
  )
}

/* ───────────────────────────────────────────────────────────────────────────
   WELCOME PRIMER — dismissible first-run guide
   ─────────────────────────────────────────────────────────────────────────── */

const WELCOME_KEY = 'bist-monitor-welcome-dismissed'

/** localStorage-backed visibility for the WelcomePrimer. Exposed as a
 * shared hook so the toggle button can live in the Signal Tower header
 * while the panel itself renders elsewhere in the page tree. */
function useWelcomePrimer(): [boolean, (open: boolean) => void] {
  const [dismissed, setDismissed] = useState(true)
  useEffect(() => {
    setDismissed(window.localStorage.getItem(WELCOME_KEY) === '1')
  }, [])
  const setOpen = (open: boolean) => {
    if (open) window.localStorage.removeItem(WELCOME_KEY)
    else window.localStorage.setItem(WELCOME_KEY, '1')
    setDismissed(!open)
  }
  return [!dismissed, setOpen]
}

function WelcomePrimer({
  open,
  onClose,
}: {
  open: boolean
  onClose: () => void
}) {
  if (!open) return null
  const dismiss = onClose

  return (
    <section className="rounded-2xl border border-border bg-card/40 p-4">
      <div className="mb-3 flex items-baseline justify-between border-b border-border/30 pb-2">
        <h2 className="font-mono text-xs font-semibold uppercase tracking-widest text-foreground/90">
          🎯 Bu sayfa nasıl okunmalı?
        </h2>
        <button
          onClick={dismiss}
          className="inline-flex items-center gap-1 font-mono text-[11px] uppercase tracking-wider text-muted-foreground hover:text-accent"
        >
          anladım <X size={10} />
        </button>
      </div>
      {/* Renk sözlüğü — score numbers, label chips and emoji throughout the
          page all encode the same severity scale. Surface it ONCE here so
          the rest of the UI can stay terse. */}
      <div className="mb-3 rounded border border-border/60 bg-background/40 p-2.5">
        <div className="mb-1.5 font-mono text-[11px] uppercase tracking-widest text-muted-foreground">
          Etiket Sözlüğü · skor ↔ renk ↔ karar
        </div>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <LabelLegend
            label="STRONG_BUY"
            range="≥ 50"
            blurb="Yüksek conviction — birden fazla algo aynı yönde sinyal veriyor"
          />
          <LabelLegend
            label="BUY"
            range="≥ 40"
            blurb="Orta-üst conviction — pozitif ama tek-noktada"
          />
          <LabelLegend
            label="HOLD"
            range="≥ 30"
            blurb="Belirsiz — izlemede tut, henüz alma"
          />
          <LabelLegend
            label="AVOID"
            range="< 30"
            blurb="Pas geç — algo desteği yok, gate'ler düşürüyor"
          />
        </div>
      </div>

      <div className="grid gap-2 font-mono text-xs leading-relaxed text-foreground/80 md:grid-cols-2 lg:grid-cols-4">
        <div className="rounded border-l-2 border-accent bg-accent/5 p-2.5">
          <div className="mb-1 font-semibold text-accent">1. MarketPulse</div>
          <p>
            Üst banttaki büyük sayı = taranan tüm sembollerin <strong>STRONG_BUY×1 + BUY×0.5</strong>
            ağırlıklı oranı. Yüksek = pazar geneli pozitif sinyal yoğunluğu.
          </p>
        </div>
        <div className="rounded border-l-2 border-accent bg-accent/5 p-2.5">
          <div className="mb-1 font-semibold text-accent">2. Signal Tower</div>
          <p>
            Bugünün ana adayları. Skorun rengi = kararın rengi (yukarıdaki sözlük). Karta
            tıkla → sağ taraftaki sidebar'da waterfall açılır.
          </p>
        </div>
        <div className="rounded border-l-2 border-accent bg-accent/5 p-2.5">
          <div className="mb-1 font-semibold text-accent">3. Algo Waterfall</div>
          <p>
            Üretim 3-algo (<strong>Momentum %40 + Trend %30 + Hacim %30</strong>) her bir hisseye
            nasıl katkı verdi? Gri çubuk = veri yok / gate fail → 0.
          </p>
        </div>
        <div className="rounded border-l-2 border-accent bg-accent/5 p-2.5">
          <div className="mb-1 font-semibold text-accent">4. Detay sayfası</div>
          <p>
            Sembol metnine tıkla → stop-loss / kâr-al / pozisyon büyüklüğü hesapları, fiyat grafiği
            ve geçmiş sinyallerin açıldığı detay sayfasına geç.
          </p>
        </div>
      </div>

      <p className="mt-3 font-mono text-[11px] leading-snug text-muted-foreground/80">
        💡 Yatırım tavsiyesi değildir — eğitim ve algoritmik tarama amaçlı.
      </p>
    </section>
  )
}

function LabelLegend({
  label,
  range,
  blurb,
}: {
  label: Label
  range: string
  blurb: string
}) {
  const sev = labelSeverity(label)
  return (
    <div className="flex items-start gap-2 rounded border border-border/40 bg-card/40 p-2">
      <span aria-hidden className="text-sm leading-none">
        {sev.emoji}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline gap-1.5">
          <span className={cn('font-mono text-[11px] font-semibold uppercase tracking-widest', sev.scoreText)}>
            {sev.tr}
          </span>
          <span className="font-mono text-[10px] tabular text-muted-foreground/80">
            {range}
          </span>
        </div>
        <p className="mt-0.5 font-mono text-[11px] leading-snug text-muted-foreground">
          {blurb}
        </p>
      </div>
    </div>
  )
}

/* ───────────────────────────────────────────────────────────────────────────
   SECTOR DISTRIBUTION — sector breakdown chip strip
   ─────────────────────────────────────────────────────────────────────────── */

function SectorDistribution({
  distribution,
  sectorCount,
  primaryCount,
}: {
  distribution: Record<string, number>
  sectorCount: number
  primaryCount: number
}) {
  const entries = Object.entries(distribution).sort((a, b) => b[1] - a[1])
  if (entries.length === 0) return null
  const total = entries.reduce((acc, [, n]) => acc + n, 0)

  // Stable color rotation across sectors using HSL hue offsets
  const HUES = [199, 142, 38, 280, 12, 200, 90, 320]

  return (
    <section className="rounded-2xl border border-border bg-card/60 p-4">
      <SectionHeader
        title="Sektör Dağılımı"
        hint={`${primaryCount} ana aday · ${sectorCount} sektör · skor gücü korunur, sektör çeşitliliği gözetilir`}
      />
      <div className="flex h-3 w-full overflow-hidden rounded-sm border border-border/60">
        {entries.map(([sector, n], i) => (
          <div
            key={sector}
            className="h-full transition-all"
            style={{
              width: `${(n / total) * 100}%`,
              background: `hsl(${HUES[i % HUES.length]} 65% 55% / 0.85)`,
            }}
            title={`${sector}: ${n}`}
          />
        ))}
      </div>
      <div className="mt-2.5 flex flex-wrap gap-x-3 gap-y-1.5 font-mono text-[11px]">
        {entries.map(([sector, n], i) => (
          <span key={sector} className="inline-flex items-center gap-1.5 text-muted-foreground">
            <span
              className="h-2 w-2 rounded-full"
              style={{ background: `hsl(${HUES[i % HUES.length]} 65% 55%)` }}
            />
            <span className="text-foreground/80">{sector}</span>
            <span className="tabular text-foreground/60">{n}</span>
          </span>
        ))}
      </div>
    </section>
  )
}

/* ───────────────────────────────────────────────────────────────────────────
   SCANNER TABLE — unified replacement for the old SupplementalBand:
   the table now shows a Rol chip per row (Ana / Ek / scanner-only) and a
   roleFilter pill row, so the sector-balanced supplemental picks are
   discoverable without a separate section.
   ─────────────────────────────────────────────────────────────────────────── */

function turkishLabel(label: Label): string {
  switch (label) {
    case 'STRONG_BUY':
      return 'GÜÇLÜ AL'
    case 'BUY':
      return 'AL'
    case 'HOLD':
      return 'TUT'
    case 'AVOID':
      return 'UZAK DUR'
  }
}

function ScoreCell({ value }: { value: number | null }) {
  if (value === null || !Number.isFinite(value)) {
    return <span className="text-muted-foreground/40">—</span>
  }
  const tone =
    value >= 70 ? 'text-pos' : value >= 50 ? 'text-pos-soft' : value >= 35 ? 'text-foreground/85' : 'text-neg-soft'
  return <span className={cn('font-mono tabular text-xs', tone)}>{Math.round(value)}</span>
}

/** Read a numeric feature with safe null/undefined → null normalization
 * so column accessors never feed NaN into the table model. */
function num(v: unknown): number | null {
  if (v === null || v === undefined) return null
  const n = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(n) ? n : null
}

/** Average daily TL volume, formatted compactly:
 *    ≥1B → "1.2B"  · ≥1M → "45M"  · ≥1K → "120K"  · else raw.
 * The trend_leaders algorithm uses 50M ₺ as its liquidity gate, so we
 * dim anything below that to signal "wouldn't survive the gate". */
function VolumeCell({ value }: { value: number | null }) {
  if (value === null) return <span className="text-muted-foreground/40">—</span>
  let text: string
  if (value >= 1_000_000_000) text = `${(value / 1_000_000_000).toFixed(1)}B`
  else if (value >= 1_000_000) text = `${Math.round(value / 1_000_000)}M`
  else if (value >= 1_000) text = `${Math.round(value / 1_000)}K`
  else text = String(Math.round(value))
  const tone =
    value >= 50_000_000
      ? 'text-foreground/85'
      : value >= 10_000_000
        ? 'text-foreground/85'
        : 'text-muted-foreground/80'
  return (
    <span className={cn('font-mono text-xs tabular', tone)} title={`Ortalama günlük hacim ≈ ${Math.round(value).toLocaleString('tr-TR')} ₺ — trend_leaders gate'i 50M ₺`}>
      {text}
    </span>
  )
}

/** Relative-volume over a 5-day baseline. The fifty_two_week algorithm
 * gates at 1.2×; ≥1.5× we read as a clear breakout. Coloring follows
 * those thresholds so a glance tells you "this one is breaking out on
 * volume". */
function RvolCell({ value }: { value: number | null }) {
  if (value === null) return <span className="text-muted-foreground/40">—</span>
  const tone =
    value >= 1.5
      ? 'text-pos'
      : value >= 1.2
        ? 'text-pos-soft'
        : value >= 1.0
          ? 'text-foreground/85'
          : 'text-neg-soft'
  return (
    <span
      className={cn('font-mono text-xs tabular', tone)}
      title="Relatif hacim (5g ortalamasına göre). fifty_two_week ≥ 1.2 gate'i; ≥ 1.5 belirgin breakout"
    >
      {value.toFixed(2)}x
    </span>
  )
}

function ChangeCell({ value }: { value: number | null }) {
  if (value === null) return <span className="text-muted-foreground">—</span>
  return (
    <span
      className={cn(
        'font-mono tabular text-xs',
        value > 0 ? 'text-pos' : value < 0 ? 'text-neg' : 'text-muted-foreground',
      )}
      title={returnTooltip(value, 'Getiri')}
    >
      {formatReturnDisplay(value)}
    </span>
  )
}

type PickRole = 'primary' | 'supplemental'
type RoleFilter = 'all' | 'picks' | 'primary' | 'supplemental' | 'scanner_only'

function RoleChip({ role }: { role: PickRole | undefined }) {
  if (role === 'primary') {
    return (
      <span
        className="inline-flex items-center gap-1 rounded border border-pos/40 bg-pos/10 px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-pos"
        title="Ana aday — sektör çeşitliliği gözetilerek seçilen top-10 listede"
      >
        <span className="h-1 w-1 rounded-full bg-pos" />
        Ana
      </span>
    )
  }
  if (role === 'supplemental') {
    return (
      <span
        className="inline-flex items-center gap-1 rounded border border-accent/40 bg-accent/10 px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-accent"
        title="Ek güçlü aday — aynı sektörde ana listeye sığmayan, hâlâ yüksek skorlu alternatif"
      >
        <span className="h-1 w-1 rounded-full bg-accent" />
        Ek
      </span>
    )
  }
  return (
    <span
      className="font-mono text-[11px] text-muted-foreground/40"
      title="Sadece tarama — pick listesine girmedi"
    >
      ·
    </span>
  )
}

const scanCh = createColumnHelper<SignalRow>()

function buildScannerColumns(roleMap: Map<string, PickRole>) {
  return [
    scanCh.display({
      id: 'role',
      header: 'Rol',
      cell: ({ row }) => <RoleChip role={roleMap.get(row.original.symbol)} />,
    }),
    scanCh.accessor('symbol', {
      header: 'Sembol',
      cell: (info) => <SymbolLink symbol={info.getValue()} />,
    }),
    scanCh.accessor('label', {
      header: 'Karar',
      cell: (info) => {
        const sev = labelSeverity(info.getValue())
        return (
          <span className={cn('rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-widest', sev.chip)}>
            {sev.tr}
          </span>
        )
      },
    }),
    scanCh.accessor('combined_score', {
      header: 'Skor',
      cell: (info) => {
        // Score color follows the label threshold (50/40/30) so the table
        // color story matches the Signal Tower and the legend in the
        // welcome primer.
        const v = info.getValue()
        const tone =
          v >= 50
            ? 'text-pos'
            : v >= 40
              ? 'text-pos-soft'
              : v >= 30
                ? 'text-warn'
                : 'text-neg'
        return (
          <span className={cn('font-mono text-sm font-bold tabular', tone)}>
            {Math.round(v)}
          </span>
        )
      },
    }),
    scanCh.accessor('sector', {
      header: 'Sektör',
      cell: (info) => (
        <span className="font-mono text-[11px] uppercase tracking-wide text-muted-foreground">
          {info.getValue() ?? '—'}
        </span>
      ),
    }),
    scanCh.accessor('last_price', {
      header: 'Fiyat',
      cell: (info) => (
        <span className="font-mono text-xs tabular text-foreground/80">
          {formatTryAmount(info.getValue())}
        </span>
      ),
    }),
    // Liquidity context — every production scoring algo consumes either
    // `avg_volume_tl` (trend_leaders ≥ 50M gate) or `rvol_5d`
    // (volume_breakout ≥ 1.5, fifty_two_week ≥ 1.2). Surfacing both in
    // the table is the simplest way to make "why is this in/out?" legible.
    scanCh.accessor((row) => num(row.features?.avg_volume_tl), {
      id: 'avg_volume_tl',
      header: 'ADV ₺',
      cell: (info) => <VolumeCell value={info.getValue()} />,
    }),
    scanCh.accessor((row) => num(row.features?.rvol_5d), {
      id: 'rvol_5d',
      header: 'RVOL',
      cell: (info) => <RvolCell value={info.getValue()} />,
    }),
    scanCh.accessor('return_1d', {
      header: '1g',
      cell: (info) => <ChangeCell value={info.getValue()} />,
    }),
    scanCh.accessor('return_5d', {
      header: '5g',
      cell: (info) => <ChangeCell value={info.getValue()} />,
    }),
    scanCh.accessor('return_1m', {
      header: '1ay',
      cell: (info) => <ChangeCell value={info.getValue()} />,
    }),
    scanCh.accessor((row) => row.scores.momentum ?? null, {
      id: 'momentum',
      header: 'Momentum',
      cell: (info) => <ScoreCell value={info.getValue()} />,
    }),
    scanCh.accessor((row) => row.scores.trend_leaders ?? null, {
      id: 'trend_leaders',
      header: 'Trend',
      cell: (info) => <ScoreCell value={info.getValue()} />,
    }),
    // NOTE: algo-score "Hacim" (volume_breakout) column removed. Most
    // rows came back empty because volume_breakout's gates are strict
    // (20d high + 2d confirmation + RVOL≥1.5); the column was almost
    // always dashes. The waterfall sidebar still shows it per-pick,
    // and the raw `ADV ₺` + `RVOL` columns above carry the liquidity
    // signal that drove the question to begin with.
    scanCh.accessor((row) => row.scores.fifty_two_week ?? null, {
      id: 'fifty_two_week',
      header: '52W',
      cell: (info) => <ScoreCell value={info.getValue()} />,
    }),
    scanCh.accessor('stop_loss', {
      header: 'Stop ₺',
      cell: (info) => {
        const v = info.getValue()
        if (v === null) return <span className="text-muted-foreground">—</span>
        return (
          <span className="font-mono text-xs tabular text-muted-foreground">
            {formatNumber(v)}
          </span>
        )
      },
    }),
  ]
}

function SymbolLink({ symbol }: { symbol: string }) {
  const qc = useQueryClient()
  const prefetch = () => {
    qc.prefetchQuery({
      queryKey: ['stock-history', symbol, 180],
      queryFn: () => fetchStockHistory(symbol, 180),
      staleTime: 30_000,
    })
  }
  return (
    <Link
      to="/stocks/$symbol"
      params={{ symbol }}
      onMouseEnter={prefetch}
      onFocus={prefetch}
      className="font-mono font-semibold tracking-wider text-foreground hover:text-accent"
    >
      {symbol}
    </Link>
  )
}

function ScannerTableSection({
  onSelectSymbol,
  selectedSym,
  roleMap,
  primaryCount,
  supplementalCount,
}: {
  onSelectSymbol: (sym: string) => void
  selectedSym: string | null
  roleMap: Map<string, PickRole>
  primaryCount: number
  supplementalCount: number
}) {
  // Default expanded so the table is visible without an extra click — the
  // collapse button is still there for users who want to focus on the
  // tower + sidebar.
  const [expanded, setExpanded] = useState(true)
  const [roleFilter, setRoleFilter] = useState<RoleFilter>('all')
  // Single-select: multi-select mixed sector rows in confusing ways.
  // null = no sector filter ("hepsi"), string = focus on that one sector.
  const [sectorFilter, setSectorFilter] = useState<string | null>(null)
  const [minScore, setMinScore] = useState(0)
  const [labelFilter, setLabelFilter] = useState<Label | null>(null)
  const [watchlistOnly, setWatchlistOnly] = useState(false)
  const [sorting, setSorting] = useState<SortingState>([
    { id: 'combined_score', desc: true },
  ])

  const { data, isLoading, isError } = useAllSignals()
  const watchlist = useWatchlist()
  const watchlistSet = useMemo(
    () => new Set(watchlist.data?.symbols ?? []),
    [watchlist.data],
  )

  const columns = useMemo(() => buildScannerColumns(roleMap), [roleMap])

  // Apply all non-sector filters first — this gives us the population we
  // measure sector counts against, so chip counts say "if you keep your
  // current filters and pick this sector, you'll see N rows" rather than
  // misleading universe-wide counts.
  const rowsBeforeSector = useMemo(() => {
    const all = data?.rows ?? []
    return all.filter((r) => {
      const role = roleMap.get(r.symbol)
      if (roleFilter === 'picks' && role === undefined) return false
      if (roleFilter === 'primary' && role !== 'primary') return false
      if (roleFilter === 'supplemental' && role !== 'supplemental') return false
      if (roleFilter === 'scanner_only' && role !== undefined) return false

      if (r.combined_score < minScore) return false
      if (labelFilter && r.label !== labelFilter) return false
      if (watchlistOnly && !watchlistSet.has(r.symbol)) return false
      return true
    })
  }, [data, roleMap, roleFilter, minScore, labelFilter, watchlistOnly, watchlistSet])

  // Per-sector counts inside the currently-filtered population. Drives
  // the sector chip rendering — only sectors with rows show up, and the
  // chip count updates as other filters change.
  const sectorCounts = useMemo(() => {
    const counts = new Map<string, number>()
    for (const r of rowsBeforeSector) {
      const sector = r.sector?.trim() || 'Bilinmiyor'
      counts.set(sector, (counts.get(sector) ?? 0) + 1)
    }
    return counts
  }, [rowsBeforeSector])

  // Auto-clear sectorFilter if the selected sector no longer exists in
  // the current filter context (e.g. role flip leaves no rows in it).
  useEffect(() => {
    if (sectorFilter !== null && !sectorCounts.has(sectorFilter)) {
      setSectorFilter(null)
    }
  }, [sectorCounts, sectorFilter])

  const rows = useMemo(() => {
    if (sectorFilter === null) return rowsBeforeSector
    return rowsBeforeSector.filter((r) => {
      const sector = r.sector?.trim() || 'Bilinmiyor'
      return sector === sectorFilter
    })
  }, [rowsBeforeSector, sectorFilter])

  function selectSector(sector: string) {
    // Click same chip again → clear; click different chip → switch.
    setSectorFilter((prev) => (prev === sector ? null : sector))
  }

  const table = useReactTable({
    data: rows,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  })

  return (
    <section className="rounded-2xl border border-border bg-card p-5">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between border-b border-border/40 pb-2 text-left"
        aria-expanded={expanded}
      >
        <div className="flex items-baseline gap-3">
          <h2 className="font-mono text-xs font-semibold uppercase tracking-widest text-foreground/90">
            Tarama Tablosu
          </h2>
          <span className="font-mono text-[11px] text-muted-foreground/90">
            {data ? `${rows.length} / ${data.rows.length} sembol` : 'yükleniyor'} · ana {primaryCount} · ek {supplementalCount}
          </span>
        </div>
        <span className="inline-flex items-center gap-1 font-mono text-[11px] uppercase tracking-wider text-muted-foreground">
          {expanded ? 'gizle' : 'göster'}
          <ChevronDown
            size={12}
            className={cn('transition-transform', expanded && 'rotate-180')}
          />
        </span>
      </button>

      {expanded && (
        <>
          <FilterRow
            minScore={minScore}
            onMinScoreChange={setMinScore}
            labelFilter={labelFilter}
            onLabelChange={setLabelFilter}
            watchlistOnly={watchlistOnly}
            onWatchlistToggle={() => setWatchlistOnly((v) => !v)}
            watchlistCount={watchlistSet.size}
            roleFilter={roleFilter}
            onRoleChange={setRoleFilter}
            primaryCount={primaryCount}
            supplementalCount={supplementalCount}
            sectorCounts={sectorCounts}
            sectorFilter={sectorFilter}
            onSelectSector={selectSector}
            onClearSector={() => setSectorFilter(null)}
          />

          <div className="mt-3 overflow-x-auto">
            {isLoading && (
              <div className="font-mono text-xs text-muted-foreground">yükleniyor...</div>
            )}
            {isError && (
              <div className="font-mono text-xs text-neg-soft">veri yüklenemedi.</div>
            )}
            {data && rows.length === 0 && (
              <div className="font-mono text-xs text-muted-foreground">
                filtreye uyan sonuç yok.
              </div>
            )}
            {data && rows.length > 0 && (
              <table className="w-full border-collapse text-sm">
                <thead>
                  {table.getHeaderGroups().map((hg) => (
                    <tr key={hg.id} className="border-b border-border">
                      {hg.headers.map((h) => {
                        const sorted = h.column.getIsSorted() as 'asc' | 'desc' | false
                        return (
                          <th
                            key={h.id}
                            onClick={h.column.getToggleSortingHandler()}
                            className="cursor-pointer whitespace-nowrap px-2 py-1.5 text-left font-mono text-[10px] uppercase tracking-widest text-muted-foreground hover:text-foreground"
                          >
                            {flexRender(h.column.columnDef.header, h.getContext())}
                            {sorted === 'asc' ? ' ↑' : sorted === 'desc' ? ' ↓' : ''}
                          </th>
                        )
                      })}
                    </tr>
                  ))}
                </thead>
                <tbody>
                  {table.getRowModel().rows.map((row) => {
                    const isSelected = row.original.symbol === selectedSym
                    return (
                      <tr
                        key={row.id}
                        onClick={() => onSelectSymbol(row.original.symbol)}
                        className={cn(
                          'cursor-pointer border-b border-border/30 transition-colors',
                          isSelected ? 'bg-accent/10' : 'hover:bg-muted/30',
                        )}
                      >
                        {row.getVisibleCells().map((cell) => (
                          <td
                            key={cell.id}
                            className="whitespace-nowrap px-2 py-1.5"
                          >
                            {flexRender(cell.column.columnDef.cell, cell.getContext())}
                          </td>
                        ))}
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            )}
          </div>
        </>
      )}
    </section>
  )
}

function FilterRow({
  minScore,
  onMinScoreChange,
  labelFilter,
  onLabelChange,
  watchlistOnly,
  onWatchlistToggle,
  watchlistCount,
  roleFilter,
  onRoleChange,
  primaryCount,
  supplementalCount,
  sectorCounts,
  sectorFilter,
  onSelectSector,
  onClearSector,
}: {
  minScore: number
  onMinScoreChange: (n: number) => void
  labelFilter: Label | null
  onLabelChange: (l: Label | null) => void
  watchlistOnly: boolean
  onWatchlistToggle: () => void
  watchlistCount: number
  roleFilter: RoleFilter
  onRoleChange: (r: RoleFilter) => void
  primaryCount: number
  supplementalCount: number
  sectorCounts: Map<string, number>
  sectorFilter: string | null
  onSelectSector: (sector: string) => void
  onClearSector: () => void
}) {
  const labels: Array<Label | null> = [null, 'STRONG_BUY', 'BUY', 'HOLD', 'AVOID']
  const roleOptions: Array<{ key: RoleFilter; label: string; count?: number; tip: string }> = [
    { key: 'all', label: 'hepsi', tip: 'Tüm taranan semboller' },
    {
      key: 'picks',
      label: 'adaylar',
      count: primaryCount + supplementalCount,
      tip: 'Ana + ek güçlü adaylar',
    },
    {
      key: 'primary',
      label: 'ana',
      count: primaryCount,
      tip: 'Sektör çeşitliliği gözetilerek seçilen top-10',
    },
    {
      key: 'supplemental',
      label: 'ek',
      count: supplementalCount,
      tip: 'Sektör içi alternatifler (ana listeye sığmayanlar)',
    },
    {
      key: 'scanner_only',
      label: 'pick dışı',
      tip: 'Pick listesine girmemiş diğer semboller',
    },
  ]

  return (
    <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 rounded border border-border/40 bg-background/30 px-3 py-2 font-mono text-[11px]">
      {/* Role filter — replaces the deprecated Ek Güçlü Adaylar section.
          Encodes the same pick metadata (primary vs supplemental) as a
          single filter pill row inside the scanner. */}
      <div className="flex flex-wrap items-center gap-1">
        <span className="text-muted-foreground">rol</span>
        {roleOptions.map((opt) => (
          <button
            key={opt.key}
            onClick={() => onRoleChange(opt.key)}
            title={opt.tip}
            className={cn(
              'inline-flex items-center gap-1 rounded-full border px-1.5 py-0.5 transition-colors',
              roleFilter === opt.key
                ? 'border-accent bg-accent/15 text-accent'
                : 'border-border text-muted-foreground hover:border-accent/40 hover:text-foreground',
            )}
          >
            {opt.label}
            {opt.count !== undefined && (
              <span className="tabular text-muted-foreground/90">{opt.count}</span>
            )}
          </button>
        ))}
      </div>

      <label className="flex items-center gap-1.5">
        <span className="text-muted-foreground">min skor</span>
        <input
          type="number"
          value={minScore}
          onChange={(e) => onMinScoreChange(Number(e.target.value) || 0)}
          min={0}
          max={100}
          step={5}
          className="w-14 rounded border border-border bg-background px-1.5 py-0.5 text-right tabular text-foreground focus:border-accent focus:outline-none"
        />
      </label>

      <div className="flex flex-wrap items-center gap-1">
        <span className="text-muted-foreground">karar</span>
        {labels.map((l) => (
          <button
            key={l ?? 'all'}
            onClick={() => onLabelChange(l)}
            className={cn(
              'rounded-full border px-2 py-0.5 transition-colors',
              labelFilter === l
                ? 'border-accent bg-accent/15 text-accent'
                : 'border-border text-muted-foreground hover:border-accent/40 hover:text-foreground',
            )}
          >
            {l === null ? 'hepsi' : turkishLabel(l)}
          </button>
        ))}
      </div>

      <button
        onClick={onWatchlistToggle}
        disabled={watchlistCount === 0}
        className={cn(
          'rounded-full border px-2 py-0.5 transition-colors disabled:opacity-40',
          watchlistOnly
            ? 'border-accent bg-accent/15 text-accent'
            : 'border-border text-muted-foreground hover:border-accent/40 hover:text-foreground',
        )}
        title={watchlistCount === 0 ? 'İzleme listesi boş' : `${watchlistCount} sembol izleniyor`}
      >
        ⭐ izleme {watchlistOnly ? '(aktif)' : ''}
      </button>

      {/* SECTOR FILTER — single-select. Multi-select was confusing
          because mixing rows from N sectors made the table hard to
          parse. Radio behavior: click a sector to focus on it; click
          again (or "hepsi") to clear. */}
      <SectorChips
        sectorCounts={sectorCounts}
        sectorFilter={sectorFilter}
        onSelectSector={onSelectSector}
        onClearSector={onClearSector}
      />
    </div>
  )
}

function SectorChips({
  sectorCounts,
  sectorFilter,
  onSelectSector,
  onClearSector,
}: {
  sectorCounts: Map<string, number>
  sectorFilter: string | null
  onSelectSector: (sector: string) => void
  onClearSector: () => void
}) {
  const VISIBLE = 8
  const [expanded, setExpanded] = useState(false)

  const sorted = useMemo(
    () =>
      Array.from(sectorCounts.entries()).sort((a, b) => {
        // Selected sector pinned to the front so it remains visible when
        // other filters shuffle counts. Otherwise sort by count desc with
        // an alphabetical tiebreaker for stable ordering across renders.
        const aSel = a[0] === sectorFilter
        const bSel = b[0] === sectorFilter
        if (aSel !== bSel) return aSel ? -1 : 1
        if (b[1] !== a[1]) return b[1] - a[1]
        return a[0].localeCompare(b[0])
      }),
    [sectorCounts, sectorFilter],
  )

  if (sorted.length === 0) {
    return (
      <div className="basis-full font-mono text-[11px] text-muted-foreground/80">
        sektör · veri yok
      </div>
    )
  }

  // When a sector is selected, always keep it visible (pinned at index 0)
  // even if it would normally fall outside the top-N window.
  const baseVisible = expanded ? sorted : sorted.slice(0, VISIBLE)
  const selectedShown =
    sectorFilter === null || baseVisible.some(([s]) => s === sectorFilter)
  const visible = selectedShown
    ? baseVisible
    : [
        ...sorted.filter(([s]) => s === sectorFilter),
        ...baseVisible,
      ].slice(0, VISIBLE)
  const hidden = sorted.length - visible.length

  return (
    <div
      className="flex w-full flex-wrap items-center gap-1 border-t border-border/30 pt-2"
      role="radiogroup"
      aria-label="Sektör filtresi"
    >
      <span className="text-muted-foreground">sektör</span>

      {/* "hepsi" radio — selected when sectorFilter is null */}
      <button
        role="radio"
        aria-checked={sectorFilter === null}
        onClick={onClearSector}
        className={cn(
          'rounded border px-1.5 py-0.5 transition-colors',
          sectorFilter === null
            ? 'border-accent bg-accent/15 text-accent'
            : 'border-border text-muted-foreground hover:border-accent/40 hover:text-foreground',
        )}
        title="Tüm sektörler"
      >
        hepsi
      </button>

      {visible.map(([sector, count]) => {
        const selected = sector === sectorFilter
        return (
          <button
            key={sector}
            role="radio"
            aria-checked={selected}
            onClick={() => onSelectSector(sector)}
            className={cn(
              'inline-flex items-center gap-1 rounded border px-1.5 py-0.5 transition-colors',
              selected
                ? 'border-accent bg-accent/15 text-accent'
                : 'border-border text-muted-foreground hover:border-accent/40 hover:text-foreground',
            )}
            title={`${sector}: ${count} sembol${selected ? ' — kaldırmak için tekrar tıkla' : ''}`}
          >
            <span className="max-w-[110px] truncate">{sector}</span>
            <span className={cn('tabular', selected ? 'text-accent/80' : 'text-muted-foreground/90')}>
              {count}
            </span>
          </button>
        )
      })}
      {!expanded && hidden > 0 && (
        <button
          onClick={() => setExpanded(true)}
          className="rounded border border-dashed border-border px-1.5 py-0.5 text-muted-foreground hover:border-accent/40 hover:text-foreground"
        >
          +{hidden} daha
        </button>
      )}
      {expanded && sorted.length > VISIBLE && (
        <button
          onClick={() => setExpanded(false)}
          className="rounded border border-dashed border-border px-1.5 py-0.5 text-muted-foreground hover:border-accent/40 hover:text-foreground"
        >
          daralt
        </button>
      )}
    </div>
  )
}
