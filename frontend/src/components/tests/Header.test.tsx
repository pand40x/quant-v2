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

  it('keeps the main navigation focused on operating surfaces plus the lab', () => {
    render(<Header />)

    expect(screen.getByText('MONITOR')).toBeInTheDocument()
    expect(screen.getByText('TRADE ADVISOR')).toBeInTheDocument()
    expect(screen.getByText('PORTFÖY')).toBeInTheDocument()
    expect(screen.getByText('STRATEJİ LAB')).toBeInTheDocument()

    expect(screen.queryByText('CANLI TAKİP')).not.toBeInTheDocument()
    expect(screen.queryByText('STRATEJİ TESTİ')).not.toBeInTheDocument()
    expect(screen.queryByText('KARŞILAŞTIRMA')).not.toBeInTheDocument()
    expect(screen.queryByText('ALGORİTMALAR')).not.toBeInTheDocument()
  })
})
