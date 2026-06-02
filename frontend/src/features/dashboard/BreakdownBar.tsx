import { cn } from '@/lib/utils'

type Props = {
  scores: number[]
}

function segmentClass(score: number): string {
  if (score >= 70) return 'bg-pos'
  if (score >= 50) return 'bg-warn'
  return 'bg-neg'
}

export default function BreakdownBar({ scores }: Props) {
  return (
    <span className="inline-flex gap-0.5 align-middle" aria-label="score breakdown by algorithm">
      {scores.map((s, i) => (
        <div
          key={i}
          data-segment
          className={cn('h-3.5 w-1.5 rounded-sm', segmentClass(s))}
          title={`Score ${i + 1}: ${Math.round(s)}`}
        />
      ))}
    </span>
  )
}
