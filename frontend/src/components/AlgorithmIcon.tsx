import { cn } from '@/lib/format'

type IconProps = {
  className?: string
  size?: number
  title?: string
}

const STROKE = 1.5

/**
 * Distinctive monoline icons for the BIST scanner algorithms.
 * Style: 24x24 viewBox, 1.5px stroke, currentColor — matches the Trader Pro
 * editorial aesthetic at any size (works down to ~12px).
 */

function svgProps(size: number) {
  return {
    width: size,
    height: size,
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: STROKE,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
  }
}

/** Cross-sectional Momentum 12-1 — ascending bars with breakout arrow. */
export function MomentumIcon({ className, size = 16, title }: IconProps) {
  return (
    <svg {...svgProps(size)} className={cn('inline-block shrink-0', className)} role="img" aria-label={title}>
      {title && <title>{title}</title>}
      <path d="M3 20V15" />
      <path d="M9 20V11" />
      <path d="M15 20V7" />
      <path d="M21 20V3" />
      <path d="M3 6l4-2 4 2 4-2 4 2" />
    </svg>
  )
}

/** Mean Reversion (RSI+Z) — oversold price returning to the mean line. */
export function MeanReversionIcon({ className, size = 16, title }: IconProps) {
  return (
    <svg {...svgProps(size)} className={cn('inline-block shrink-0', className)} role="img" aria-label={title}>
      {title && <title>{title}</title>}
      <path d="M3 12h18" strokeDasharray="2 2" opacity="0.6" />
      <path d="M3 6c3 0 3 12 6 12s3-12 6-12 3 12 6 12" />
      <path d="M19 14l2 4 2-4" transform="translate(-2 0)" />
    </svg>
  )
}

/** Volatility Filter (ATR-14) — price oscillation inside a volatility envelope. */
export function VolFilterIcon({ className, size = 16, title }: IconProps) {
  return (
    <svg {...svgProps(size)} className={cn('inline-block shrink-0', className)} role="img" aria-label={title}>
      {title && <title>{title}</title>}
      <path d="M2 5h20" opacity="0.7" />
      <path d="M2 19h20" opacity="0.7" />
      <path d="M3 12l3-5 3 8 3-6 3 7 3-4 3 3" />
    </svg>
  )
}

/** Piotroski F-Score — balance-sheet quality checklist. */
export function FScoreIcon({ className, size = 16, title }: IconProps) {
  return (
    <svg {...svgProps(size)} className={cn('inline-block shrink-0', className)} role="img" aria-label={title}>
      {title && <title>{title}</title>}
      <path d="M6 2h9l5 5v14a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1z" />
      <path d="M15 2v5h5" />
      <path d="M9 11h7" opacity="0.6" />
      <path d="M9 14h7" opacity="0.6" />
      <path d="M9 18l2 2 4-5" strokeWidth="2" />
    </svg>
  )
}

/** Regime Filter (BIST100 200d MA) — bull/bear gate above/below the trend line. */
export function RegimeIcon({ className, size = 16, title }: IconProps) {
  return (
    <svg {...svgProps(size)} className={cn('inline-block shrink-0', className)} role="img" aria-label={title}>
      {title && <title>{title}</title>}
      <circle cx="12" cy="12" r="9" />
      <path d="M3 12h18" strokeDasharray="2 2" opacity="0.6" />
      <path d="M7 9l3-3 3 3" />
      <path d="M17 15l-3 3-3-3" opacity="0.45" />
    </svg>
  )
}

/** Analyst Consensus — speech bubble + target marker (upside arrow). */
export function AnalystIcon({ className, size = 16, title }: IconProps) {
  return (
    <svg {...svgProps(size)} className={cn('inline-block shrink-0', className)} role="img" aria-label={title}>
      {title && <title>{title}</title>}
      <path d="M4 6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-7l-4 3v-3H6a2 2 0 0 1-2-2z" />
      <circle cx="9" cy="10.5" r="0.75" fill="currentColor" />
      <circle cx="12" cy="10.5" r="0.75" fill="currentColor" />
      <circle cx="15" cy="10.5" r="0.75" fill="currentColor" />
    </svg>
  )
}

/** Bank Quality Score — building façade with capital pillars. */
export function BankFScoreIcon({ className, size = 16, title }: IconProps) {
  return (
    <svg {...svgProps(size)} className={cn('inline-block shrink-0', className)} role="img" aria-label={title}>
      {title && <title>{title}</title>}
      <path d="M3 9l9-5 9 5" />
      <path d="M5 9v11" />
      <path d="M9 9v11" />
      <path d="M15 9v11" />
      <path d="M19 9v11" />
      <path d="M3 20h18" />
      <path d="M3 11h18" opacity="0.6" />
    </svg>
  )
}

/** Insurance Quality Score — protective shield around an asset. */
export function InsuranceIcon({ className, size = 16, title }: IconProps) {
  return (
    <svg {...svgProps(size)} className={cn('inline-block shrink-0', className)} role="img" aria-label={title}>
      {title && <title>{title}</title>}
      <path d="M12 2L4 6v6c0 5 3.5 8.5 8 10 4.5-1.5 8-5 8-10V6l-8-4z" />
      <path d="M9 12l2 2 4-5" />
    </svg>
  )
}

const ICONS: Record<string, (p: IconProps) => JSX.Element> = {
  momentum: MomentumIcon,
  momentum_12_1: MomentumIcon,
  mean_rev: MeanReversionIcon,
  vol_filter: VolFilterIcon,
  fscore: FScoreIcon,
  bank_fscore: BankFScoreIcon,
  insurance_fscore: InsuranceIcon,
  regime: RegimeIcon,
  analyst: AnalystIcon,
  trend_leaders: MomentumIcon,
  fifty_two_week: MomentumIcon,
  volume_breakout: MomentumIcon,
  low_risk_momentum: VolFilterIcon,
  quality_value_momentum: FScoreIcon,
  sector_rotation_short: RegimeIcon,
  momentum_acceleration: MomentumIcon,
  short_momentum_3_1: MomentumIcon,
  relative_breakout_vs_index: MomentumIcon,
  mean_reversion_rsi: MeanReversionIcon,
  residual_momentum: MomentumIcon,
}

const TITLES: Record<string, string> = {
  momentum: 'Momentum 12-1',
  momentum_12_1: 'Momentum 12-1',
  mean_rev: 'Mean Reversion (RSI+Z)',
  vol_filter: 'Volatility Filter (ATR)',
  fscore: 'Piotroski F-Score',
  bank_fscore: 'Bank Quality Score',
  insurance_fscore: 'Insurance Quality Score',
  regime: 'Regime Filter',
  analyst: 'Analyst Consensus',
  trend_leaders: 'Trend Liderleri',
  fifty_two_week: '52 Hafta Gücü',
  volume_breakout: 'Hacimli Kırılım',
  low_risk_momentum: 'Düşük Riskli Momentum',
  quality_value_momentum: 'Kalite-Değer-Momentum',
  sector_rotation_short: 'Sektör Rotasyonu (kısa)',
  momentum_acceleration: 'Momentum Hızlanma',
  short_momentum_3_1: 'Kısa Momentum 3-1',
  relative_breakout_vs_index: 'Endeks Kırılımı',
  mean_reversion_rsi: 'Mean Reversion RSI',
  residual_momentum: 'Residual Momentum',
}

/** Resolve algorithm slug → icon component. Falls back to null for unknown slugs. */
export function AlgorithmIcon({
  slug,
  className,
  size = 16,
  withTitle = true,
}: {
  slug: string
  className?: string
  size?: number
  withTitle?: boolean
}) {
  const Icon = ICONS[slug]
  if (!Icon) return null
  return <Icon className={className} size={size} title={withTitle ? TITLES[slug] : undefined} />
}

/** Semantic color class per algorithm — keeps icons visually distinct in lists. */
export function algorithmColor(slug: string): string {
  switch (slug) {
    case 'momentum':
    case 'momentum_12_1':
      return 'text-pos'
    case 'mean_rev':
    case 'mean_reversion_rsi':
      return 'text-warn'
    case 'vol_filter':
      return 'text-accent'
    case 'fscore':
      return 'text-pos-soft'
    case 'regime':
      return 'text-muted-foreground'
    case 'analyst':
      return 'text-accent'
    case 'bank_fscore':
      return 'text-pos-soft'
    case 'insurance_fscore':
      return 'text-accent'
    case 'trend_leaders':
      return 'text-pos'
    case 'fifty_two_week':
      return 'text-pos-soft'
    case 'volume_breakout':
      return 'text-accent'
    case 'low_risk_momentum':
      return 'text-warn'
    case 'quality_value_momentum':
      return 'text-pos-soft'
    case 'sector_rotation_short':
      return 'text-pos'
    case 'momentum_acceleration':
      return 'text-pos'
    case 'short_momentum_3_1':
      return 'text-pos-soft'
    case 'relative_breakout_vs_index':
      return 'text-accent'
    case 'residual_momentum':
      return 'text-accent'
    default:
      return 'text-muted-foreground'
  }
}
