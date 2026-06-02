import { useState } from 'react'

import { Button } from '@/components/ui/button'
import {
  useAddToWatchlist,
  useRemoveFromWatchlist,
  useWatchlist,
} from '@/hooks/useWatchlist'
import { useOpenPosition } from '@/hooks/usePositions'

/**
 * Compact "Watchlist'e ekle / Pozisyon aç" widget rendered on the stock detail page.
 * The position form expands inline when the user clicks "Pozisyon Aç".
 */
export default function QuickActions({ symbol, lastPrice }: { symbol: string; lastPrice: number | null }) {
  const watchlist = useWatchlist()
  const add = useAddToWatchlist()
  const remove = useRemoveFromWatchlist()
  const isInWatchlist = watchlist.data?.symbols.includes(symbol) ?? false

  const [openFormVisible, setOpenFormVisible] = useState(false)

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        {isInWatchlist ? (
          <Button
            variant="outline"
            size="sm"
            onClick={() => remove.mutate(symbol)}
            disabled={remove.isPending}
            title="İzleme listesinden çıkar"
          >
            ★ İzleme Listesinden Çıkar
          </Button>
        ) : (
          <Button
            variant="outline"
            size="sm"
            onClick={() => add.mutate(symbol)}
            disabled={add.isPending}
            title="İzleme listesine ekle"
          >
            ☆ İzleme Listesine Ekle
          </Button>
        )}
        <Button
          size="sm"
          onClick={() => setOpenFormVisible((v) => !v)}
        >
          {openFormVisible ? 'İptal' : '+ Pozisyon Aç'}
        </Button>
      </div>
      {openFormVisible && (
        <QuickOpenForm
          symbol={symbol}
          defaultPrice={lastPrice}
          onDone={() => setOpenFormVisible(false)}
        />
      )}
    </div>
  )
}

function QuickOpenForm({
  symbol,
  defaultPrice,
  onDone,
}: {
  symbol: string
  defaultPrice: number | null
  onDone: () => void
}) {
  const open = useOpenPosition()
  const [side, setSide] = useState<'long' | 'short'>('long')
  const [quantity, setQuantity] = useState('')
  const [amount, setAmount] = useState('')
  const [entryPrice, setEntryPrice] = useState(defaultPrice ? defaultPrice.toFixed(2) : '')
  const [entryDate, setEntryDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [error, setError] = useState<string | null>(null)

  const price = parseFloat(entryPrice)
  const priceValid = Number.isFinite(price) && price > 0

  function onQuantityChange(v: string) {
    setQuantity(v)
    if (v === '') return setAmount('')
    const q = parseFloat(v)
    if (Number.isFinite(q) && priceValid) setAmount((q * price).toFixed(2))
  }

  function onAmountChange(v: string) {
    setAmount(v)
    if (v === '') return setQuantity('')
    const a = parseFloat(v)
    if (Number.isFinite(a) && priceValid) setQuantity((a / price).toFixed(4))
  }

  function onPriceChange(v: string) {
    setEntryPrice(v)
    const p = parseFloat(v)
    if (!Number.isFinite(p) || p <= 0) return
    if (amount !== '') {
      const a = parseFloat(amount)
      if (Number.isFinite(a)) setQuantity((a / p).toFixed(4))
    } else if (quantity !== '') {
      const q = parseFloat(quantity)
      if (Number.isFinite(q)) setAmount((q * p).toFixed(2))
    }
  }

  function submit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    const qty = parseFloat(quantity)
    const px = parseFloat(entryPrice)
    if (!(px > 0)) return setError('Giriş fiyatı > 0 olmalı')
    if (!(qty > 0)) return setError('Tutar veya Adet > 0 olmalı')
    open.mutate(
      {
        symbol,
        quantity: qty,
        entry_price: px,
        entry_date: new Date(`${entryDate}T00:00:00Z`).toISOString(),
        side,
      },
      {
        onSuccess: () => onDone(),
        onError: (e) => setError(String((e as Error).message)),
      },
    )
  }

  return (
    <form
      onSubmit={submit}
      className="rounded border border-border bg-card/30 p-3"
    >
      <div className="mb-2 font-mono text-[10px] text-muted-foreground">
        Tutar (₺) VEYA Adet gir — diğeri otomatik hesaplanır
      </div>
      <div className="grid grid-cols-2 gap-2 md:grid-cols-6">
        <FieldLabel label="Yön">
          <select
            value={side}
            onChange={(e) => setSide(e.target.value as 'long' | 'short')}
            className="h-8 w-full rounded border border-border bg-background px-2 font-mono text-xs uppercase text-foreground focus:border-accent focus:outline-none"
          >
            <option value="long">LONG</option>
            <option value="short">SHORT</option>
          </select>
        </FieldLabel>
        <FieldLabel label="Tutar (₺)">
          <input
            value={amount}
            onChange={(e) => onAmountChange(e.target.value)}
            type="number"
            min="0"
            step="any"
            placeholder="100000"
            className="h-8 w-full rounded border border-border bg-background px-2 font-mono text-xs text-foreground focus:border-accent focus:outline-none"
          />
        </FieldLabel>
        <FieldLabel label="Adet (hisse)">
          <input
            value={quantity}
            onChange={(e) => onQuantityChange(e.target.value)}
            type="number"
            min="0"
            step="any"
            placeholder="100"
            className="h-8 w-full rounded border border-border bg-background px-2 font-mono text-xs text-foreground focus:border-accent focus:outline-none"
          />
        </FieldLabel>
        <FieldLabel label="Giriş Fiyatı (₺)">
          <input
            value={entryPrice}
            onChange={(e) => onPriceChange(e.target.value)}
            type="number"
            min="0"
            step="any"
            placeholder="22.50"
            className="h-8 w-full rounded border border-border bg-background px-2 font-mono text-xs text-foreground focus:border-accent focus:outline-none"
          />
        </FieldLabel>
        <FieldLabel label="Tarih">
          <input
            value={entryDate}
            onChange={(e) => setEntryDate(e.target.value)}
            type="date"
            className="h-8 w-full rounded border border-border bg-background px-2 font-mono text-xs text-foreground focus:border-accent focus:outline-none"
          />
        </FieldLabel>
        <div className="flex items-end">
          <Button type="submit" size="sm" disabled={open.isPending} className="w-full">
            {open.isPending ? '...' : 'Aç'}
          </Button>
        </div>
      </div>
      {error && (
        <div className="mt-2 font-mono text-xs text-neg-soft">{error}</div>
      )}
    </form>
  )
}

function FieldLabel({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
        {label}
      </span>
      {children}
    </label>
  )
}
