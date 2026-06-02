# Frontend (bist-frontend)

Vite + React + TS + Tailwind + shadcn/ui. SPA, statik hosting.

## Lokal Geliştirme

```bash
cp .env.example .env.local
# VITE_API_BASE_URL'i ayarla (varsayılan localhost:8000)

npm install
npm run dev
```

http://localhost:5173

## Test

```bash
npm run test
```

## Build

```bash
npm run build      # dist/ üretir
npm run preview    # dist'i serve eder (smoke test için)
```

## Yapı

```
src/
├── routes/                 # TanStack Router file-based routes (route per page)
├── features/
│   ├── dashboard/          # bugünün ranked picks + scanner tablosu
│   ├── stock-detail/       # /stocks/$symbol — fiyat grafiği + skor breakdown
│   ├── backtest/           # backtest UI: equity chart, walk-forward, verdict
│   └── portfolio/          # watchlist + positions tabları
├── hooks/                  # TanStack Query wrapper hook'ları (cross-feature)
├── lib/                    # api client, format util, chart color tokens
├── components/             # shared UI parçaları
│   └── ui/                 # shadcn primitives (button, badge, vs.)
├── test/                   # vitest global setup
└── index.css               # Tailwind base + tema CSS değişkenleri
```

## shadcn component eklemek

```bash
npx shadcn@latest add <component>     # örn. dialog, dropdown-menu
```
