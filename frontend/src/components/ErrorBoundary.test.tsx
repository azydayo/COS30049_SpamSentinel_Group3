// The top-level error boundary shows its message and a Reload button when a child throws while rendering.
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ErrorBoundary } from './ErrorBoundary'

function Broken(): never {
  throw new Error('boom')
}

afterEach(cleanup)

describe('ErrorBoundary', () => {
  it('renders its children when nothing throws', () => {
    render(<ErrorBoundary><p>fine</p></ErrorBoundary>)
    expect(screen.getByText('fine')).toBeTruthy()
  })
  it('shows the message and a Reload button when a child throws', () => {
    // React and the boundary both log the error, and jsdom reports the rethrown error event: keep the run quiet.
    const quiet = vi.spyOn(console, 'error').mockImplementation(() => {})
    const swallow = (e: ErrorEvent) => e.preventDefault()
    window.addEventListener('error', swallow)
    render(<ErrorBoundary><Broken /></ErrorBoundary>)
    window.removeEventListener('error', swallow)
    expect(screen.getByRole('alert').textContent).toContain('Something went wrong on this page. Reload to try again.')
    expect(screen.getByRole('button', { name: 'Reload' })).toBeTruthy()
    quiet.mockRestore()
  })
})
