import { useState } from 'react'

import { cn } from '@/lib/format'

type Props = {
  text: string
  className?: string
  /** Optional anchor — defaults to a small "?" pill. Pass children to wrap any element. */
  children?: React.ReactNode
}

/** Hover-activated tooltip for explaining a technical term in plain Turkish.
 *
 * Usage:
 *   <InfoTooltip text="RSI 70 üzerinde 'aşırı alınmış', 30 altı 'aşırı satılmış'." />
 *   <InfoTooltip text="...">  <span>özel anchor</span>  </InfoTooltip>
 *
 * Visual: tiny circled "?" the user can hover to see the explanation. The
 * tooltip is positioned absolutely below the anchor; the parent should be
 * inline so adjacent text doesn't shift.
 */
export default function InfoTooltip({ text, className, children }: Props) {
  const [open, setOpen] = useState(false)
  return (
    <span className={cn('relative inline-flex items-center', className)}>
      <span
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => setOpen(false)}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        tabIndex={0}
        role="button"
        aria-label="Açıklama göster"
        className="cursor-help"
      >
        {children ?? (
          <span className="ml-1 inline-flex h-3.5 w-3.5 items-center justify-center rounded-full border border-muted-foreground/40 text-[8px] font-bold text-muted-foreground hover:border-accent hover:text-accent">
            ?
          </span>
        )}
      </span>
      {open && (
        <span
          role="tooltip"
          className="absolute left-1/2 top-full z-50 mt-1 w-64 -translate-x-1/2 rounded border border-border bg-card px-2.5 py-1.5 font-mono text-[10px] leading-snug text-foreground shadow-lg"
        >
          {text}
        </span>
      )}
    </span>
  )
}
