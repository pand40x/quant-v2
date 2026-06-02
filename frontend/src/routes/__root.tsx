import { createRootRoute, Outlet } from '@tanstack/react-router'

import { GlobalTopBar } from '@/components/MonitorChrome'

function RootLayout() {
  // All surfaces use the Trader-Pro GlobalTopBar chrome.
  return (
    <main className="min-h-screen bg-background text-foreground">
      <GlobalTopBar />
      <Outlet />
    </main>
  )
}

export const Route = createRootRoute({
  component: RootLayout,
})
