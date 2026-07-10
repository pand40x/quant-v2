/* ──────────────────────────────────────────────────────────────────────────
   FACTOR CATALOG — single source of truth (SSOT)

   The strategy's factor metadata (labels, combiner weights, gate logic, plain-
   language verdicts, sector gates) lives HERE and only here. The Monitor score
   waterfall/diagnostics (routes/monitor.tsx) and the stock-detail Score
   Breakdown (features/stock-detail/ScoreBreakdown.tsx) both consume it, so the
   two views can never drift apart again (they had — different labels, a dead
   `volume_breakout`, a duplicated `fifty_two_week`, mixed mean-reversion keys).

   Keys are the canonical names the API adapter (lib/api.ts) guarantees are
   present in Signal.scores (it back-fills both canonical and backend-alias keys).
   `weight` mirrors backend strategy/builtin.py MOMENTUM_BREAKOUT.weights
   (6 scoring factors, Σ = 1.03). `short` is the compact label the Monitor
   uses in its width-constrained rows; ScoreBreakdown uses the full `label`.
   ────────────────────────────────────────────────────────────────────────── */

export type GateOp = '>' | '>=' | '<' | '<=' | '==' | 'true'

export interface GateCheck {
  feature: string // key in Signal.features
  op: GateOp
  threshold?: number // required for numeric ops
  label: string // human-Turkish reason if this gate fails
  format?: (v: number) => string // optional pretty-formatting
}

export type SectorGate = 'non-bank-non-insurance' | 'bank' | 'insurance' | null

export interface FactorMeta {
  key: string // Signal.scores dict key (canonical)
  label: string // full label (stock-detail)
  short?: string // compact label (monitor); falls back to `label`
  plain: { good: string; neutral: string; bad: string }
  gates: GateCheck[] // evaluated in order; first failing one explains a missing score
  fallbackMissingNote: string // shown when no gate failed but the score is still missing
  sectorGate: SectorGate // hide the factor outside its relevant sector
  weight?: number // combiner weight; 0 / undefined for observability-only factors
}

export const fmtPct = (v: number): string => `${(v * 100).toFixed(1)}%`
export const fmtNum = (v: number, digits = 2): string => v.toFixed(digits)

/* ── SCORING — feeds combined_score via the missing_as_zero combiner ────────── */
export const SCORING_FACTORS: FactorMeta[] = [
  {
    key: 'momentum_12_1',
    label: 'Momentum 12-1',
    weight: 0.3305,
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
    weight: 0.1226,
    sectorGate: null,
    fallbackMissingNote: 'Trend lider kriterleri karşılanmadı',
    gates: [
      { feature: 'ret20d', op: '>', threshold: 0, label: '20-gün getiri pozitif değil', format: fmtPct },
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
    weight: 0.2073,
    sectorGate: null,
    fallbackMissingNote: '52-hafta zirvesi yakınında değil',
    gates: [
      { feature: 'proximity_52w', op: '>=', threshold: 90, label: '52-hafta zirvesine uzak (yakınlık < %90)', format: (v) => `${fmtNum(v)}%` },
      { feature: 'ret20d', op: '>', threshold: 0, label: '20-gün getiri pozitif değil', format: fmtPct },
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
    weight: 0.2646,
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
    weight: 0.0281,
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
    weight: 0.0769,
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

/* ── OBSERVABILITY — computed every pass, NOT in combined_score ──────────────
   Backend-produced factors are listed; `insurance_fscore` is the sole explicit
   unavailable-data placeholder until an insurer PIT source exists. */
export const OBSERVABILITY_FACTORS: FactorMeta[] = [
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
    short: 'Mean Rev (RSI+Z)',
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
    short: 'Piotroski F',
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
    label: 'Bank Quality Score',
    short: 'Bank F-Score',
    sectorGate: 'bank',
    fallbackMissingNote: 'BDDK CAR/NPL verisi yok',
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
    short: 'Insurance F',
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
    label: 'Analyst Consensus',
    short: 'Analist',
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
    key: 'vol_filter',
    label: 'Volatility Filter (ATR)',
    short: 'Düşük Vol (ATR)',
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
    key: 'low_risk_momentum',
    label: 'Düşük Riskli Momentum',
    short: 'Düşük Risk Mom',
    sectorGate: null,
    fallbackMissingNote: 'En az 140 fiyat barı veya sonlu volatilite yok',
    gates: [],
    plain: {
      good: 'Momentum risk başına verimli; oynaklık kontrollü.',
      neutral: 'Risk-ayarlı momentum orta.',
      bad: 'Momentum, oynaklık/drawdown riskine göre zayıf.',
    },
  },
  {
    key: 'quality_value_momentum',
    label: 'Kalite-Değer-Momentum',
    short: 'Kalite-Değer-Mom',
    sectorGate: 'non-bank-non-insurance',
    fallbackMissingNote: 'Net kâr, aktif, pay adedi veya fiyat verisi eksik',
    gates: [],
    plain: {
      good: 'Kalite, değer ve momentum birlikte destekliyor.',
      neutral: 'Faktör karışımı orta düzeyde.',
      bad: 'Kalite/değer/momentum karışımı zayıf.',
    },
  },
  {
    key: 'value_composite',
    label: 'Değer Bileşiği',
    sectorGate: 'non-bank-non-insurance',
    fallbackMissingNote: 'Pozitif E/P veya B/P için PIT fundamental veri eksik',
    gates: [],
    plain: {
      good: 'Kazanç ve defter değeri verimleri kesitsel olarak cazip.',
      neutral: 'Değerleme evren ortalamasında.',
      bad: 'Değerleme kesitsel olarak pahalı.',
    },
  },
  {
    key: 'gross_profitability',
    label: 'Brüt Kârlılık',
    sectorGate: 'non-bank-non-insurance',
    fallbackMissingNote: 'Brüt kâr veya toplam aktif verisi eksik',
    gates: [],
    plain: {
      good: 'Aktif başına brüt kârlılık güçlü.',
      neutral: 'Brüt kârlılık orta düzeyde.',
      bad: 'Aktif başına brüt kârlılık zayıf.',
    },
  },
  {
    key: 'low_volatility',
    label: 'Düşük Volatilite',
    sectorGate: null,
    fallbackMissingNote: 'En az 60 günlük getiri verisi yok',
    gates: [],
    plain: {
      good: '120 günlük gerçekleşen volatilite düşük.',
      neutral: 'Gerçekleşen volatilite normal.',
      bad: 'Gerçekleşen volatilite yüksek.',
    },
  },
  {
    key: 'foreign_flow',
    label: 'Yabancı Akışı',
    sectorGate: null,
    fallbackMissingNote: 'Yabancı oranı tarihçesi yok',
    gates: [],
    plain: {
      good: 'Yabancı sahiplik değişimi olumlu.',
      neutral: 'Yabancı akışı nötr.',
      bad: 'Yabancı sahiplik değişimi olumsuz.',
    },
  },
  {
    key: 'dilution_flag',
    label: 'Sermaye Sulanması',
    sectorGate: null,
    fallbackMissingNote: 'Sermaye olayı verisi yok',
    gates: [],
    plain: {
      good: 'Yakın dönemde sulandırıcı bedelli sermaye artırımı yok.',
      neutral: 'Sermaye olayı etkisi sınırlı.',
      bad: 'Yakın dönem bedelli sermaye artırımı sulanma riski taşıyor.',
    },
  },
  {
    key: 'health_score',
    label: 'Sinyal Sağlığı',
    sectorGate: null,
    fallbackMissingNote: 'Sağlık bileşenleri hesaplanamadı',
    gates: [],
    plain: {
      good: 'Altı bileşenli teknik sağlık güçlü.',
      neutral: 'Teknik sağlık karışık.',
      bad: 'Teknik sağlık zayıf veya bozuluyor.',
    },
  },
]

export const SCORING_WEIGHTS: Record<string, number> = Object.fromEntries(
  SCORING_FACTORS.map((f) => [f.key, f.weight ?? 0]),
)
export const SCORING_WEIGHT_DENOM = SCORING_FACTORS.reduce((sum, f) => sum + (f.weight ?? 0), 0)

/* ── Shared helpers ─────────────────────────────────────────────────────────── */
export function scoreVerdict(score: number): 'good' | 'neutral' | 'bad' {
  if (score >= 65) return 'good'
  if (score >= 40) return 'neutral'
  return 'bad'
}

/** First failing gate as plain Turkish, including the current feature value. */
export function firstFailingGate(features: Record<string, unknown>, gates: GateCheck[]): string | null {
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
      case '>': passed = v > gate.threshold; break
      case '>=': passed = v >= gate.threshold; break
      case '<': passed = v < gate.threshold; break
      case '<=': passed = v <= gate.threshold; break
      case '==': passed = v === gate.threshold; break
    }
    if (!passed) {
      const formatted = gate.format ? gate.format(v) : fmtNum(v)
      return `${gate.label} · şu an: ${formatted}`
    }
  }
  return null
}

/** Plain-text line for a factor row: verdict copy if scored, else gate-fail
 * explanation, else the fallback hint. */
export function rowExplanation(
  meta: FactorMeta,
  raw: number | null,
  features: Record<string, unknown>,
): { text: string; tone: 'good' | 'neutral' | 'bad' | 'missing' } {
  if (raw !== null && Number.isFinite(raw)) {
    const verdict = scoreVerdict(raw)
    return { text: meta.plain[verdict], tone: verdict }
  }
  const gateText = meta.gates.length > 0 ? firstFailingGate(features, meta.gates) : null
  return { text: gateText ?? meta.fallbackMissingNote, tone: 'missing' }
}

export function isFactorRelevantForSector(gate: SectorGate, sector: string | null | undefined): boolean {
  if (gate === null) return true
  const s = (sector ?? '').toLowerCase()
  if (gate === 'bank') return s === 'banka'
  if (gate === 'insurance') return s === 'sigorta'
  if (gate === 'non-bank-non-insurance') return s !== 'banka' && s !== 'sigorta'
  return true
}
