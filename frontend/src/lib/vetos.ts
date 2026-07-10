/** Human-readable Turkish labels + explanations for backend veto reasons.
 *
 * Each veto entry has:
 *  - label: short tag shown in compact lists/badges
 *  - title: full sentence shown on detail pages / tooltips
 *  - severity: 'info' | 'warn' | 'danger' for visual styling
 */

export type VetoSeverity = 'info' | 'warn' | 'danger'

export interface VetoInfo {
  key: string
  label: string
  title: string
  severity: VetoSeverity
}

const VETO_TABLE: Record<string, Omit<VetoInfo, 'key'>> = {
  atr_score_penalty: {
    label: 'ATR cezası',
    title:
      'ATR/fiyat %5,5 üzerindeyken birleşik skordan her ek yüzde-puan için 6 puan düşülür.',
    severity: 'warn',
  },
  panic_regime: {
    label: 'Piyasa paniği',
    title:
      'BIST100 60g ATR/fiyat %4 üzerinde veya USDTRY 20g volatilitesi %2,5 üzerinde; skor 40 ile sınırlandı.',
    severity: 'danger',
  },
  high_volatility: {
    label: 'Yüksek volatilite',
    title:
      'Hissenin ATR/fiyat oranı %6 üzerinde; birleşik skor 49,99 ile sınırlandı ve STRONG_BUY engellendi.',
    severity: 'warn',
  },
  bear_regime: {
    label: 'Ayı rejimi',
    title:
      'BIST100 200 günlük ortalamasının altında; birleşik skor 49,99 ile sınırlandı ve STRONG_BUY engellendi.',
    severity: 'warn',
  },
}

export function vetoInfo(key: string): VetoInfo {
  const entry = VETO_TABLE[key]
  if (entry) return { key, ...entry }
  return {
    key,
    label: key,
    title: key,
    severity: 'info',
  }
}

export function vetoBadgeClasses(severity: VetoSeverity): string {
  switch (severity) {
    case 'danger':
      return 'bg-neg/15 text-neg-soft border border-neg/30'
    case 'warn':
      return 'bg-warn/15 text-warn border border-warn/30'
    case 'info':
    default:
      return 'bg-muted text-muted-foreground border border-border'
  }
}
