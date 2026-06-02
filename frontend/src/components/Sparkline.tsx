type Props = {
  values: number[]
  width?: number
  height?: number
}

const POS_COLOR = '#22c55e'
const NEG_COLOR = '#ef4444'
const FLAT_COLOR = '#94a3b8'

export default function Sparkline({ values, width = 64, height = 18 }: Props) {
  if (values.length < 2) return null

  const min = Math.min(...values)
  const max = Math.max(...values)
  const range = max - min || 1

  const points = values.map((v, i) => {
    const x = (i / (values.length - 1)) * width
    const y = height - ((v - min) / range) * height
    return [x, y]
  })

  const d = `M ${points.map(([x, y]) => `${x.toFixed(2)},${y.toFixed(2)}`).join(' L ')}`

  const first = values[0]
  const last = values[values.length - 1]
  const stroke = last > first ? POS_COLOR : last < first ? NEG_COLOR : FLAT_COLOR

  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
      <path d={d} stroke={stroke} strokeWidth="1.5" fill="none" />
    </svg>
  )
}
