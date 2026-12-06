import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { BatchAccount, FeatureMeta } from '../api/types'

const mocks = vi.hoisted(() => ({
  mutate: vi.fn(),
  showToast: vi.fn(),
  isPending: false,
  error: null as { detail: string } | null,
}))

vi.mock('../api/hooks', () => ({
  useReview: () => ({
    mutate: mocks.mutate,
    isPending: mocks.isPending,
    error: mocks.error,
  }),
}))

vi.mock('./Toast', () => ({
  useToast: () => ({ show: mocks.showToast }),
}))

import { ReviewPanel } from './ReviewPanel'

const band = { low: 0.35, high: 0.65 }

const features: FeatureMeta[] = [
  {
    name: 'followers_count',
    category: 'profile',
    unit: 'accounts',
    description: 'Number of followers',
    integer: true,
    binary: false,
    valid_range: { min: 0, max: null },
    typical_range: { p01: 0, p99: 10000 },
    train_median: 100,
  },
]

const account: BatchAccount = {
  row: 1,
  account_ref: 'QA-001-spam',
  spam_score: 0.82,
  label: 'likely_spam',
  top_feature: 'followers_count',
  review: null,
}

function showPanel(
  selected: BatchAccount | null = account,
  onClose = vi.fn(),
) {
  const view = render(
    <ReviewPanel
      batchId={7}
      account={selected}
      band={band}
      features={features}
      onClose={onClose}
    />,
  )
  return { ...view, onClose }
}

beforeEach(() => {
  mocks.mutate.mockReset()
  mocks.showToast.mockReset()
  mocks.isPending = false
  mocks.error = null
})

afterEach(cleanup)

describe('ReviewPanel', () => {
  it('does not show the panel when no account is selected', () => {
    showPanel(null)
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('shows the account score, label and main reason', () => {
    showPanel()
    expect(screen.getByRole('dialog').textContent).toContain('Review account QA-001-spam')
    expect(screen.getByText('Spam score 0.82')).toBeTruthy()
    expect(screen.getByText('Likely spam')).toBeTruthy()
    expect(screen.getByText(/Followers count \(Number of followers\)/)).toBeTruthy()
  })

  it('shows the three moderator decisions', () => {
    showPanel()
    expect(screen.getByRole('radio', { name: /Spam/ })).toBeTruthy()
    expect(screen.getByRole('radio', { name: /Genuine/ })).toBeTruthy()
    expect(screen.getByRole('radio', { name: /Escalate/ })).toBeTruthy()
  })

  it('starts with no decision and an empty notes field', () => {
    showPanel()
    expect((screen.getByLabelText('Notes (optional)') as HTMLTextAreaElement).value).toBe('')
    expect(screen.getByText('0 of 500 characters used')).toBeTruthy()
  })

  it('loads a saved decision and its notes', () => {
    showPanel({
      ...account,
      review: { decision: 'genuine', notes: 'Checked by a moderator.' },
    })
    expect((screen.getByRole('radio', { name: /Genuine/ }) as HTMLInputElement).checked).toBe(true)
    expect((screen.getByLabelText('Notes (optional)') as HTMLTextAreaElement).value).toBe('Checked by a moderator.')
  })

  it('requires a decision before saving', () => {
    showPanel()
    fireEvent.click(screen.getByRole('button', { name: 'Save decision' }))
    expect(screen.getByText('Choose Spam, Genuine or Escalate.')).toBeTruthy()
    expect(mocks.mutate).not.toHaveBeenCalled()
  })

  it('saves a Spam decision and its notes', () => {
    const onClose = vi.fn()
    showPanel(account, onClose)
    fireEvent.click(screen.getByRole('radio', { name: /Spam/ }))
    fireEvent.change(screen.getByLabelText('Notes (optional)'), { target: { value: 'Confirmed spam.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save decision' }))

    expect(mocks.mutate).toHaveBeenCalledWith(
      { batchId: 7, row: 1, decision: 'spam', notes: 'Confirmed spam.' },
      expect.objectContaining({ onSuccess: expect.any(Function) }),
    )

    const options = mocks.mutate.mock.calls[0][1] as { onSuccess: () => void }
    options.onSuccess()
    expect(mocks.showToast).toHaveBeenCalledWith('Decision saved')
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('saves a Genuine decision', () => {
    showPanel()
    fireEvent.click(screen.getByRole('radio', { name: /Genuine/ }))
    fireEvent.click(screen.getByRole('button', { name: 'Save decision' }))
    expect(mocks.mutate).toHaveBeenCalledWith(
      { batchId: 7, row: 1, decision: 'genuine', notes: '' },
      expect.objectContaining({ onSuccess: expect.any(Function) }),
    )
  })

  it('saves an Escalate decision', () => {
    showPanel()
    fireEvent.click(screen.getByRole('radio', { name: /Escalate/ }))
    fireEvent.click(screen.getByRole('button', { name: 'Save decision' }))
    expect(mocks.mutate).toHaveBeenCalledWith(
      { batchId: 7, row: 1, decision: 'escalate', notes: '' },
      expect.objectContaining({ onSuccess: expect.any(Function) }),
    )
  })

  it('updates the notes counter and shows the remaining characters', () => {
    showPanel()
    fireEvent.change(screen.getByLabelText('Notes (optional)'), { target: { value: 'a'.repeat(450) } })
    expect(screen.getByText('450 of 500 characters used')).toBeTruthy()
    expect(screen.getByRole('status').textContent).toBe('50 characters left')
    expect((screen.getByLabelText('Notes (optional)') as HTMLTextAreaElement).maxLength).toBe(500)
  })

  it('disables saving while a review is pending', () => {
    mocks.isPending = true
    showPanel()
    const button = screen.getByRole('button', { name: 'Saving...' }) as HTMLButtonElement
    expect(button.disabled).toBe(true)
    expect(mocks.mutate).not.toHaveBeenCalled()
  })

  it('shows an error returned by the server', () => {
    mocks.error = { detail: 'The review could not be saved.' }
    showPanel()
    expect(screen.getByRole('alert').textContent).toContain('The review could not be saved.')
  })

  it('closes the panel when Cancel is selected', () => {
    const onClose = vi.fn()
    showPanel(account, onClose)
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(onClose).toHaveBeenCalledTimes(1)
  })
})
