import { AlgorithmIcon, algorithmColor } from '@/components/AlgorithmIcon'
import { cn, scoreColor } from '@/lib/format'
import { vetoBadgeClasses, vetoInfo } from '@/lib/vetos'
import type { SignalRow } from '@/lib/api'

/* ──────────────────────────────────────────────────────────────────────────
   GATE DEFINITIONS
   Mirrors the back-end algorithm gate logic so the UI can explain WHICH gate
   blocked a missing score using the features dict the runner already wrote
   to Signal.features.
   ────────────────────────────────────────────────────────────────────────── */

type GateOp = '>' | '>=' | '<' | '<=' | '==' | 'true'

interface GateCheck {
  feature: string                  // key in Signal.features
  op: GateOp
  threshold?: number               // required for numeric ops
  label: string                    // human reason if this gate fails
  format?: (v: number) => string   // optional pretty-formatting
}

function fmtPct(v: number): string {
  return `${(v * 100).toFixed(1)}%`
}

function fmtNum(v: number, digits = 2): string {
  return v.toFixed(digits)
}

function evaluateGate(features: Record<string, unknown>, gate: GateCheck): { passed: boolean; value: number | boolean | null } {
  const raw = features[gate.feature]
  if (raw === undefined || raw === null) return { passed: false, value: null }
  if (gate.op === 'true') {
    const v = Boolean(raw)
    return { passed: v, value: v }
  }
  const v = typeof raw === 'number' ? raw : Number(raw)
  if (!Number.isFinite(v) || gate.threshold === undefined) return { passed: false, value: v }
  switch (gate.op) {
    case '>': return { passed: v > gate.threshold, value: v }
    case '>=': return { passed: v >= gate.threshold, value: v }
    case '<': return { passed: v < gate.threshold, value: v }
    case '<=': return { passed: v <= gate.threshold, value: v }
    case '==': return { passed: v === gate.threshold, value: v }
  }
}

function firstFailingGate(features: Record<string, unknown>, gates: GateCheck[]): string | null {
  for (const gate of gates) {
    const { passed, value } = evaluateGate(features, gate)
    if (!passed) {
      if (value === null) return `${gate.label} (veri yok)`
      if (typeof value === 'boolean') return gate.label
      const formatted = gate.format ? gate.format(value) : fmtNum(value)
      return `${gate.label} · şu an: ${formatted}`
    }
  }
  return null
}

/* ──────────────────────────────────────────────────────────────────────────
   ALGORITHM SLOT DEFINITIONS
   ────────────────────────────────────────────────────────────────────────── */

type SectorGate = 'non-bank-non-insurance' | 'bank' | 'insurance' | null

interface AlgoSlot {
  key: string                              // Signal.scores dict key
  label: string
  plain: { good: string; neutral: string; bad: string }
  sectorGate: SectorGate
  /** Gate checks, evaluated in order. First failing gate is shown. */
  gates: GateCheck[]
  /** Fallback shown when no gate failed but score is still missing
   *  (e.g. data unavailable upstream). */
  fallbackMissingNote: string
}

const SCORING_SLOTS: AlgoSlot[] = [
  {
    key: 'momentum_12_1',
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
      { feature: 'avg_volume_tl', op: '>=', threshold: 50_000_000, label: 'Likidite eşiği altında (< 50M TL)' },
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
  {
    key: 'residual_momentum',
    label: 'Residual Momentum',
    sectorGate: null,
    fallbackMissingNote: 'Endeksten arındırılmış momentum hesaplanamadı',
    gates: [],
    plain: {
      good: 'Piyasa beta etkisinden arındırılmış momentum güçlü.',
      neutral: 'Residual momentum nötr.',
      bad: 'Momentum büyük ölçüde endeks hareketinden geliyor.',
    },
  },
]

const OBSERVABILITY_SLOTS: AlgoSlot[] = [
  // Faz 5: skorlamadan çıkarılıp gözleme alındı (negatif-IC / gürültü).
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
    key: 'mean_reversion_rsi',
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
    key: 'fscore',
    label: 'Piotroski F-Score',
    sectorGate: 'non-bank-non-insurance',
    fallbackMissingNote: 'Fundamental veri yok',
    gates: [],
    plain: {
      good: 'Bilanço sağlam — Piotroski kalite eşiğinin üstünde.',
      neutral: 'Bilanço ortalama.',
      bad: 'Bilanço zayıf — temel göstergeler olumsuz.',
    },
  },
  {
    key: 'bank_fscore',
    label: 'Bank Quality Score',
    sectorGate: 'bank',
    fallbackMissingNote: 'BDDK oranı yok',
    gates: [],
    plain: {
      good: 'Banka kalitesi yüksek — güçlü sermaye, kârlılık iyileşiyor.',
      neutral: 'Banka kalitesi orta — sermaye yeterli ama büyüme tartışmalı.',
      bad: 'Banka kalitesi zayıf — sermaye gergin, daralma var.',
    },
  },
  {
    key: 'insurance_fscore',
    label: 'Insurance Quality Score',
    sectorGate: 'insurance',
    fallbackMissingNote: 'Sigorta verisi yok',
    gates: [],
    plain: {
      good: 'Sigorta kalitesi yüksek — sermaye yeterliği güçlü.',
      neutral: 'Sigorta kalitesi orta — sermaye yeterli.',
      bad: 'Sigorta kalitesi zayıf — solvency riski.',
    },
  },
  {
    key: 'analyst',
    label: 'Analyst Consensus',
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
    key: 'volume_breakout',
    label: 'Hacimli Kırılım',
    sectorGate: null,
    fallbackMissingNote: 'Hacimli kırılım koşulları sağlanmadı',
    gates: [
      { feature: 'is_20d_high', op: 'true', label: '20-gün zirvesi yok' },
      { feature: 'confirmation_2d', op: 'true', label: '2-gün yeşil mum teyidi yok' },
      { feature: 'rvol_5d', op: '>=', threshold: 1.5, label: 'Relatif hacim yetersiz (RVOL < 1.5)', format: fmtNum },
    ],
    plain: {
      good: 'Hacimli kırılım teyidi güçlü.',
      neutral: 'Kırılım/hacim teyidi orta.',
      bad: 'Kırılım teyidi zayıf veya hacim yetersiz.',
    },
  },
  {
    key: 'vol_filter',
    label: 'Volatility Filter (ATR)',
    sectorGate: null,
    fallbackMissingNote: 'ATR hesaplanamadı',
    gates: [],
    plain: {
      good: 'Düşük oynaklık — pozisyon güvenli boyutlandırılabilir.',
      neutral: 'Normal oynaklık.',
      bad: 'Yüksek oynaklık — küçük pozisyon önerilir.',
    },
  },
  {
    key: 'low_risk_momentum',
    label: 'Düşük Riskli Momentum',
    sectorGate: null,
    fallbackMissingNote: 'Risk-ayarlı momentum kriterleri karşılanmadı',
    gates: [
      { feature: 'return_20d', op: '>', threshold: 0.015, label: '20-gün getiri eşik altı (< %1.5)', format: fmtPct },
      { feature: 'atr_pct', op: '<', threshold: 4.5, label: 'Oynaklık çok yüksek (ATR ≥ %4.5)', format: (v) => `${fmtNum(v)}%` },
      { feature: 'r2_log_price', op: '>', threshold: 0.5, label: 'Trend kalitesi düşük (R² ≤ 0.50)', format: fmtNum },
    ],
    plain: {
      good: 'Momentum risk başına verimli; oynaklık kontrollü.',
      neutral: 'Risk ayarlı momentum orta.',
      bad: 'Momentum oynaklık/drawdown riskine göre zayıf.',
    },
  },
  {
    key: 'quality_value_momentum',
    label: 'Kalite-Değer-Momentum',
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

/* ──────────────────────────────────────────────────────────────────────────
   HELPERS
   ────────────────────────────────────────────────────────────────────────── */

function isSlotRelevantForSector(slot: AlgoSlot, sector: string | null | undefined): boolean {
  if (slot.sectorGate === null) return true
  const s = (sector ?? '').toLowerCase()
  if (slot.sectorGate === 'bank') return s === 'banka'
  if (slot.sectorGate === 'insurance') return s === 'sigorta'
  if (slot.sectorGate === 'non-bank-non-insurance') return s !== 'banka' && s !== 'sigorta'
  return true
}

function scoreVerdict(score: number): 'good' | 'neutral' | 'bad' {
  if (score >= 65) return 'good'
  if (score >= 40) return 'neutral'
  return 'bad'
}

function scoreCategoryLabel(score: number): string {
  if (score >= 85) return 'Çok güçlü'
  if (score >= 70) return 'Güçlü'
  if (score >= 55) return 'Orta-üst'
  if (score >= 40) return 'Orta'
  if (score >= 25) return 'Zayıf'
  return 'Çok zayıf'
}

function combinedVerdictExplanation(label: string, score: number, coverage: { scored: number; total: number }): string {
  const cat = scoreCategoryLabel(score)
  const action = label === 'STRONG_BUY' ? 'Yüksek convicition alım adayı'
    : label === 'BUY' ? 'Alım adayı'
    : label === 'HOLD' ? 'İzlemede tut'
    : 'Mevcutsa azalt / yenisi alma'
  const coverageNote = coverage.scored < coverage.total
    ? ` Dikkat: ${coverage.total} üretim algoritmasından sadece ${coverage.scored} tanesi puan üretti — ${coverage.total - coverage.scored} algo gate'i geçemedi ve combined_score yeniden normalize edildi.`
    : ''
  return `${cat} skor → ${action}. Karar tek başına bu sayıya göre değil, alt-skorların hangilerinin yüksek olduğuna göre verilmeli.${coverageNote}`
}

/* ──────────────────────────────────────────────────────────────────────────
   ROW + SECTION + BADGE COMPONENTS
   ────────────────────────────────────────────────────────────────────────── */

function AlgoRow({
  slot,
  score,
  features,
}: {
  slot: AlgoSlot
  score: number | undefined
  features: Record<string, unknown>
}) {
  const hasScore = score !== undefined && score !== null && Number.isFinite(score)
  const verdict = hasScore ? scoreVerdict(score!) : null
  const plain = verdict ? slot.plain[verdict] : null

  // For missing scores, try to explain WHICH gate failed using features.
  const missingExplanation = hasScore
    ? null
    : (slot.gates.length > 0 ? firstFailingGate(features, slot.gates) : null) ?? slot.fallbackMissingNote

  return (
    <div className={cn(
      'rounded border bg-background/50 p-2',
      hasScore ? 'border-border/40' : 'border-border/20 opacity-70',
    )}>
      <div className="flex items-center gap-2">
        <span className="flex w-44 items-center gap-2 font-mono text-xs text-muted-foreground">
          <AlgorithmIcon
            slug={slot.key}
            size={14}
            className={algorithmColor(slot.key)}
            withTitle={false}
          />
          <span className="truncate">{slot.label}</span>
        </span>
        <div className="h-2 flex-1 overflow-hidden rounded-full bg-muted">
          {hasScore && (
            <div
              className={cn(
                'h-full',
                score! >= 75 ? 'bg-pos' : score! >= 60 ? 'bg-pos-soft' : score! >= 45 ? 'bg-muted-foreground' : 'bg-neg-soft'
              )}
              style={{ width: `${score!}%` }}
            />
          )}
        </div>
        <span className="w-14 text-right font-mono text-xs tabular">
          {hasScore ? (
            <>{Math.round(score!)} <span className="text-muted-foreground/60">{scoreCategoryLabel(score!).split(' ')[0]}</span></>
          ) : (
            <span className="text-muted-foreground/40">—</span>
          )}
        </span>
      </div>
      <p className={cn(
        'ml-46 mt-1 pl-2 font-mono text-[10px] leading-snug',
        hasScore ? 'text-foreground/70' : 'text-muted-foreground/60 italic',
      )}>
        → {plain ?? missingExplanation}
      </p>
    </div>
  )
}

function Section({
  title,
  hint,
  slots,
  scores,
  features,
  sector,
}: {
  title: string
  hint: string
  slots: AlgoSlot[]
  scores: Record<string, number>
  features: Record<string, unknown>
  sector: string | null | undefined
}) {
  const relevantSlots = slots.filter((s) => isSlotRelevantForSector(s, sector))
  if (relevantSlots.length === 0) return null
  return (
    <div className="space-y-2">
      <div className="flex items-baseline justify-between border-b border-border/30 pb-1">
        <h4 className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted-foreground">
          {title}
        </h4>
        <span className="font-mono text-[10px] text-muted-foreground/60">{hint}</span>
      </div>
      <div className="space-y-2">
        {relevantSlots.map((slot) => (
          <AlgoRow
            key={slot.key}
            slot={slot}
            score={scores[slot.key]}
            features={features}
          />
        ))}
      </div>
    </div>
  )
}

function ScoringCoverageBadge({ scored, total }: { scored: number; total: number }) {
  const ratio = scored / total
  const tone = ratio >= 0.999 ? 'pos'
    : ratio >= 0.66 ? 'warn'
    : ratio >= 0.33 ? 'mid'
    : 'neg'
  const colors: Record<typeof tone, string> = {
    pos: 'border-pos/40 bg-pos/10 text-pos',
    warn: 'border-amber-400/40 bg-amber-400/10 text-amber-200',
    mid: 'border-orange-400/40 bg-orange-400/10 text-orange-200',
    neg: 'border-neg/40 bg-neg/10 text-neg',
  }
  const note = ratio >= 0.999 ? 'tam destek'
    : ratio >= 0.66 ? 'kısmi destek'
    : ratio >= 0.33 ? 'tek-algo destek'
    : 'desteksiz'
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-[10px]',
        colors[tone],
      )}
      title={`${scored}/${total} üretim algoritması puan üretti — combined_score yalnızca puanlayan algolardan hesaplandı.`}
    >
      {scored}/{total} algo · {note}
    </span>
  )
}

/* ──────────────────────────────────────────────────────────────────────────
   ROOT
   ────────────────────────────────────────────────────────────────────────── */

export default function ScoreBreakdown({ signal }: { signal: SignalRow }) {
  const scores = signal.scores ?? {}
  const features = (signal.features ?? {}) as Record<string, unknown>

  // Compute production scoring coverage (how many of the scoring_algos
  // actually produced a score for this symbol).
  const scoringSlotsForSector = SCORING_SLOTS.filter((s) =>
    isSlotRelevantForSector(s, signal.sector),
  )
  const scoredCount = scoringSlotsForSector.filter((s) => {
    const v = scores[s.key]
    return v !== undefined && v !== null && Number.isFinite(v)
  }).length
  const coverage = { scored: scoredCount, total: scoringSlotsForSector.length }

  return (
    <div className="rounded border border-border bg-card p-4">
      <h3 className="mb-3 font-mono text-xs uppercase tracking-widest text-muted-foreground">
        Score Breakdown
      </h3>
      <div className="mb-2 flex flex-wrap items-baseline gap-3">
        <span className={cn('font-mono text-5xl font-bold tabular', scoreColor(signal.combined_score))}>
          {Math.round(signal.combined_score)}
        </span>
        <span className="font-mono text-sm text-muted-foreground">
          / 100 — {scoreCategoryLabel(signal.combined_score)}
        </span>
        <ScoringCoverageBadge scored={coverage.scored} total={coverage.total} />
      </div>
      <p className="mb-4 font-mono text-[11px] leading-snug text-foreground/80">
        {combinedVerdictExplanation(signal.label, signal.combined_score, coverage)}
      </p>

      <div className="space-y-5">
        <Section
          title="Üretim Skoru"
          hint="combined_score'a girer · 6 algoritma (momentum, trend, 52h, sektör, endeks-kırılım, residual momentum)"
          slots={SCORING_SLOTS}
          scores={scores}
          features={features}
          sector={signal.sector}
        />
        <Section
          title="Diagnostik / Observability"
          hint="combined_score'a girmez — karşılaştırma için"
          slots={OBSERVABILITY_SLOTS}
          scores={scores}
          features={features}
          sector={signal.sector}
        />
      </div>

      {signal.veto_reasons.length > 0 && (
        <div className="mt-5 space-y-1.5">
          <h4 className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
            Uyarılar / Vetolar ({signal.veto_reasons.length})
          </h4>
          <ul className="space-y-1">
            {signal.veto_reasons.map((v) => {
              const info = vetoInfo(v)
              return (
                <li
                  key={v}
                  className={cn(
                    'rounded px-2 py-1.5 font-mono text-[10px] leading-snug',
                    vetoBadgeClasses(info.severity)
                  )}
                >
                  <span className="font-semibold">⚠ {info.label}</span>
                  <span className="ml-2 opacity-80">{info.title}</span>
                </li>
              )
            })}
          </ul>
        </div>
      )}
    </div>
  )
}
