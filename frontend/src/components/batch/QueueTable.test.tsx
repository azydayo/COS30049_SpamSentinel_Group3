import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { BatchAccount, ReviewBand } from '../../api/types'
import { QueueTable } from './QueueTable'

const band: ReviewBand = { low: 0.35, high: 0.65 }

const spamAccount: BatchAccount = {
  row: 1,
  account_ref: 'QA-001-spam',
  spam_score: 0.95,
  label: 'likely_spam',
  top_feature: 'distinct_mentions_per_tweet',
  review: null,
}

const genuineAccount: BatchAccount = {
  row: 2,
  account_ref: 'QA-002-genuine',
  spam_score: 0.05,
  label: 'likely_genuine',
  top_feature: 'followers_count',
  review: { decision: 'genuine', notes: 'Reviewed and looks genuine.' },
}

const reviewAccount: BatchAccount = {
  row: 3,
  account_ref: 'QA-003-review',
  spam_score: 0.5,
  label: 'needs_review',
  top_feature: null,
  review: { decision: 'escalate', notes: '' },
}

function show(accounts: BatchAccount[] = [spamAccount, genuineAccount, reviewAccount], sort: 'score_desc' | 'score_asc' = 'score_desc') {
  const onToggleSort = vi.fn()
  const onReview = vi.fn()
  const view = render(
    <QueueTable accounts={accounts} band={band} sort={sort} onToggleSort={onToggleSort} onReview={onReview} />,
  )
  return { ...view, onToggleSort, onReview }
}

afterEach(cleanup)

describe('QueueTable', () => {
  it('shows the queue table and its columns', () => {
    show()

    expect(screen.getByRole('region', { name: 'Queue table' })).toBeTruthy()
    expect(screen.getByRole('table')).toBeTruthy()
    expect(screen.getByRole('columnheader', { name: 'Row' })).toBeTruthy()
    expect(screen.getByRole('columnheader', { name: 'Account' })).toBeTruthy()
    expect(screen.getByRole('columnheader', { name: /Spam score/ })).toBeTruthy()
    expect(screen.getByRole('columnheader', { name: 'Label' })).toBeTruthy()
    expect(screen.getByRole('columnheader', { name: 'Main reason' })).toBeTruthy()
    expect(screen.getByRole('columnheader', { name: 'Decision' })).toBeTruthy()
  })

  it('shows account details, labels, reasons and unreviewed status', () => {
    show()

    const row = screen.getByRole('row', { name: /QA-001-spam/ })
    expect(within(row).getByText('0.95')).toBeTruthy()
    expect(within(row).getByText('Likely spam')).toBeTruthy()
    expect(within(row).getByText('Distinct mentions per tweet')).toBeTruthy()
    expect(within(row).getByText('Not reviewed')).toBeTruthy()
  })

  it('shows the saved decision for an account that has been reviewed', () => {
    show([genuineAccount])

    const row = screen.getByRole('row', { name: /QA-002-genuine/ })
    expect(within(row).getByText('Likely genuine')).toBeTruthy()
    expect(within(row).getByText('Genuine')).toBeTruthy()
    expect(within(row).getByRole('button', { name: 'Change decision for row 2, QA-002-genuine' })).toBeTruthy()
  })

  it('shows the needs-review label and an escalated decision', () => {
    show([reviewAccount])

    const row = screen.getByRole('row', { name: /QA-003-review/ })
    expect(within(row).getByText('Needs review')).toBeTruthy()
    expect(within(row).getByText('Escalate')).toBeTruthy()
  })

  it('shows none when an account reference or main reason is missing', () => {
    const account: BatchAccount = { ...spamAccount, row: 4, account_ref: null, top_feature: null }
    show([account])

    const row = screen.getByRole('row', { name: /none/ })
    expect(within(row).getAllByText('none')).toHaveLength(2)
    expect(within(row).getByRole('button', { name: 'Review row 4' })).toBeTruthy()
  })

  it('marks the score column as highest first and calls the sort handler', () => {
    const { onToggleSort } = show([spamAccount], 'score_desc')
    const header = screen.getByRole('columnheader', { name: /Spam score/ })

    expect(header.getAttribute('aria-sort')).toBe('descending')
    fireEvent.click(within(header).getByRole('button', { name: 'Spam score (highest first)' }))
    expect(onToggleSort).toHaveBeenCalledTimes(1)
  })

  it('marks the score column as lowest first when ascending', () => {
    show([spamAccount], 'score_asc')
    const header = screen.getByRole('columnheader', { name: /Spam score/ })

    expect(header.getAttribute('aria-sort')).toBe('ascending')
    expect(within(header).getByRole('button', { name: 'Spam score (lowest first)' })).toBeTruthy()
  })

  it('passes the selected account to the review handler', () => {
    const { onReview } = show([spamAccount, genuineAccount])

    fireEvent.click(screen.getByRole('button', { name: 'Review row 1, QA-001-spam' }))
    expect(onReview).toHaveBeenCalledTimes(1)
    expect(onReview).toHaveBeenCalledWith(spamAccount)
  })

  it('uses the Change button for an account with a saved decision', () => {
    const { onReview } = show([genuineAccount])

    fireEvent.click(screen.getByRole('button', { name: 'Change decision for row 2, QA-002-genuine' }))
    expect(onReview).toHaveBeenCalledWith(genuineAccount)
  })

  it('does not open the review panel when the row itself is clicked', () => {
    const { onReview } = show([spamAccount])

    fireEvent.click(screen.getByRole('row', { name: /QA-001-spam/ }))
    expect(onReview).not.toHaveBeenCalled()
  })

  it('keeps the table headers when the queue has no accounts', () => {
    show([])

    expect(screen.getByRole('table')).toBeTruthy()
    expect(screen.getByRole('columnheader', { name: 'Account' })).toBeTruthy()
    expect(screen.getAllByRole('row')).toHaveLength(1)
  })
})
