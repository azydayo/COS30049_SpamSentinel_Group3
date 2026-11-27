// Regression tests for toasts (R17): the live regions exist before any message (so the first one is announced), each
// toast has a Dismiss button, saves go after 5 seconds and errors stay until dismissed.
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ToastProvider, useToast } from './Toast'

function Buttons() {
  const toast = useToast()
  return (
    <>
      <button type="button" onClick={() => toast.show('Decision saved')}>save</button>
      <button type="button" onClick={() => toast.show('The export failed. Try again.', 'error')}>fail</button>
    </>
  )
}
const view = () => render(<ToastProvider><Buttons /></ToastProvider>)

beforeEach(() => { vi.useFakeTimers() })
afterEach(() => { cleanup(); vi.useRealTimers() })

describe('Toast', () => {
  it('renders both live regions, empty, before any message', () => {
    view()
    expect(screen.getByRole('status').textContent).toBe('')
    expect(screen.getByRole('alert').textContent).toBe('')
  })

  it('announces a save in the polite region and an error in the assertive one', () => {
    view()
    const status = screen.getByRole('status')
    const alert = screen.getByRole('alert')
    fireEvent.click(screen.getByText('save'))
    fireEvent.click(screen.getByText('fail'))
    expect(screen.getByRole('status')).toBe(status) // the same element: the region was not re-created
    expect(status.textContent).toBe('Decision saved')
    expect(alert.textContent).toBe('The export failed. Try again.')
  })

  it('removes a toast with its Dismiss button', () => {
    view()
    fireEvent.click(screen.getByText('save'))
    fireEvent.click(screen.getByRole('button', { name: 'Dismiss: Decision saved' }))
    expect(screen.queryByRole('button', { name: /Dismiss/ })).toBeNull()
    expect(screen.getByRole('status').textContent).toBe('')
  })

  it('lets a save go after 5 seconds but keeps an error until it is dismissed', () => {
    view()
    fireEvent.click(screen.getByText('save'))
    fireEvent.click(screen.getByText('fail'))
    act(() => { vi.advanceTimersByTime(5000) })
    expect(screen.queryByRole('button', { name: 'Dismiss: Decision saved' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Dismiss: The export failed. Try again.' })).toBeTruthy()
    act(() => { vi.advanceTimersByTime(60000) })
    expect(screen.getByRole('alert').textContent).toBe('The export failed. Try again.')
  })
})
