import { Link } from '@tanstack/react-router'

import { PRODUCT_NAV_ITEMS } from '@/lib/productSurfaces'

export default function Header() {
  return (
    <header className="border-b border-border bg-card/40">
      <div className="flex items-center justify-between px-6 py-3">
        <div>
          <Link to="/" className="font-mono text-lg font-semibold tracking-wider text-accent">
            BIST100 Quant Scanner
          </Link>
          <p className="text-xs text-muted-foreground">Algoritmik hisse tarama · kişisel kullanım</p>
        </div>
        <nav className="flex gap-4 font-mono text-xs">
          {PRODUCT_NAV_ITEMS.map((item) => (
            <Link
              key={item.to}
              to={item.to}
              className="text-muted-foreground hover:text-foreground"
              activeProps={{ className: 'text-accent' }}
              title={item.title}
            >
              {item.label}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  )
}
