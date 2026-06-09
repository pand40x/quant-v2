import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

// Mock TanStack Router's Link for unit testing this component in isolation
vi.mock('@tanstack/react-router', () => ({
  Link: ({ children, activeProps: _activeProps, ...props }: any) => <a {...props}>{children}</a>,
}))

import Header from '../Header'

describe('Header', () => {
  it('renders the app title', () => {
    render(<Header />)
    expect(screen.getByText(/BIST100 Quant Scanner/i)).toBeInTheDocument()
  })

  it('shows tagline subtitle', () => {
    render(<Header />)
    expect(screen.getByText(/Algoritmik hisse tarama/i)).toBeInTheDocument()
  })

  it('keeps the main navigation focused on the v2 operating surfaces', () => {
    render(<Header />)

    // Nav reconciled to the v2-backed surfaces (Advisor/Portföy/Lab removed).
    expect(screen.getByText('MONİTÖR')).toBeInTheDocument()
    expect(screen.getByText('STRATEJİ')).toBeInTheDocument()
    expect(screen.getByText('BACKTEST')).toBeInTheDocument()
    expect(screen.getByText('VERİ SAĞLIĞI')).toBeInTheDocument()

    expect(screen.queryByText('TRADE ADVISOR')).not.toBeInTheDocument()
    expect(screen.queryByText('PORTFÖY')).not.toBeInTheDocument()
    expect(screen.queryByText('ALGORİTMALAR')).not.toBeInTheDocument()
  })
})
