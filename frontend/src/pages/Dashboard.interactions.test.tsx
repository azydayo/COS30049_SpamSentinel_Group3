import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { BatchAccount, BatchListItem, Label } from '../api/types'

let list: BatchListItem[] = []
let checks: { label: Label }[] = []
let batchesLoading = false
let batchesError = false
let batchResult: { isError: boolean; error?: { detail: string }; data?: { summary: typeof summary; accounts: BatchAccount[]; total_matching: number } }
let histogramResult: { isError: boolean; error?: { detail: string }; data?: { bins: unknown[] } }
const batchCalls: { id: number | undefined; enabled?: boolean }[] = []
const progressCalls: { id: number | undefined; active: boolean }[] = []
const histogramCalls: { id: number | undefined; enabled: boolean }[] = []

const summary = {
  total: 50,
  scored: 50,
  counts: { likely_spam: 20, needs_review: 10, likely_genuine: 20 },
  reviewed: 3,
  decisions: { spam: 1, genuine: 1, escalate: 1 },
  model_version: 'a2-final',
  review_band: { low: 0.35, high: 0.65 },
  expires_at: '2030-01-01T00:00:00Z',
  status: 'done',
  rejected_rows: [],
  rejected_total: 0,
}

const latestBatch = (id = 8): BatchListItem => ({
  ...summary,
  id,
  name: 'QA batch',
  created: '2026-12-03T10:00:00Z',
})

const accounts: BatchAccount[] = [
  { row: 1, account_ref: 'QA-001-spam', spam_score: 0.96, label: 'likely_spam', top_feature: 'digits_per_tweet_max', review: null },
  { row: 2, account_ref: 'QA-002-genuine', spam_score: 0.08, label: 'likely_genuine', top_feature: 'followers_count', review: null },
]

vi.mock('../api/hooks', () => ({
  useModel: () => ({ data: { review_band: { low: 0.35, high: 0.65 } } }),
  useBatches: () => ({ isLoading: batchesLoading, isError: batchesError, error: { detail: 'Batch list failed.' }, data: list }),
  usePredictions: () => ({ isLoading: false, isError: false, data: checks }),
  useBatch: (id: number | undefined, _query: unknown, options: { enabled?: boolean } = {}) => {
    batchCalls.push({ id, enabled: options.enabled })
    return batchResult
  },
  useBatchProgress: (id: number | undefined, active: boolean) => {
    progressCalls.push({ id, active })
    return { phase: 'done', scored: 50, total: 50 }
  },
  useBatchHistogram: (id: number | undefined, enabled: boolean) => {
    histogramCalls.push({ id, enabled })
    return histogramResult
  },
}))

vi.mock('../components/charts/DecisionDonut', () => ({
  DecisionDonut: ({ counts, onSelect }: { counts: Record<string, number>; onSelect: (key: 'spam' | 'genuine' | 'escalate' | 'unreviewed') => void }) => (
    <div data-testid="decision-donut">
      <span>{JSON.stringify(counts)}</span>
      <button type="button" onClick={() => onSelect('spam')}>Show spam decisions</button>
    </div>
  ),
}))

vi.mock('../components/charts/ScoreHistogram', () => ({
  ScoreHistogram: ({ onSelectRange }: { onSelectRange: (range: { min: number; max: number; exclusive: boolean }) => void }) => (
    <div data-testid="score-histogram">
      <button type="button" onClick={() => onSelectRange({ min: 0.8, max: 1, exclusive: false })}>Show high scores</button>
    </div>
  ),
}))

import Dashboard from './Dashboard'

function LocationText() {
  const location = useLocation()
  return <output data-testid="location">{location.pathname}{location.search}</output>
}

function view() {
  return render(<MemoryRouter><Dashboard /><LocationText /></MemoryRouter>)
}

beforeEach(() => {
  list = []
  checks = []
  batchesLoading = false
  batchesError = false
  batchResult = { isError: false, data: { summary, accounts, total_matching: accounts.length } }
  histogramResult = { isError: false, data: { bins: [] } }
  batchCalls.length = 0
  progressCalls.length = 0
  histogramCalls.length = 0
})

afterEach(cleanup)

describe('Dashboard interactions', () => {
  it('shows a loading message while batches are loading', () => {
    batchesLoading = true
    view()
    expect(screen.getByText('Loading your dashboard...')).toBeTruthy()
  })

  it('shows an error when the batch list cannot be loaded', () => {
    batchesError = true
    view()
    expect(screen.getByRole('alert').textContent).toContain('Could not load your dashboard.')
    expect(screen.getByRole('alert').textContent).toContain('Batch list failed.')
  })

  it('shows the latest completed batch and the accounts waiting for review', () => {
    list = [
      { ...latestBatch(6), name: 'Older batch', created: '2026-12-01T10:00:00Z' },
      latestBatch(8),
    ]
    view()
    expect(screen.getByText(/Latest batch: QA batch, 50 accounts/)).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Next to review' })).toBeTruthy()
    expect(screen.getByText('QA-001-spam')).toBeTruthy()
    expect(screen.getByText('QA-002-genuine')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Review row 1, QA-001-spam' }).getAttribute('href')).toBe('/batch?batch=8&row=1')
  })

  it('shows review progress and the batch model version', () => {
    list = [latestBatch()]
    view()
    expect(screen.getByText(/of 50 reviewed/)).toBeTruthy()
    expect(screen.getByRole('progressbar', { name: 'Accounts reviewed in the latest batch' }).getAttribute('value')).toBe('3')
    expect(screen.getByText(/Model a2-final/)).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Open this batch' }).getAttribute('href')).toBe('/batch?batch=8')
  })

  it('shows a message when every account already has a decision', () => {
    list = [latestBatch()]
    batchResult = { isError: false, data: { summary, accounts: [], total_matching: 0 } }
    view()
    expect(screen.getByText(/Every account in the latest batch has a decision/)).toBeTruthy()
  })

  it('shows an error when the top accounts cannot be loaded', () => {
    list = [latestBatch()]
    batchResult = { isError: true, error: { detail: 'Queue unavailable.' } }
    view()
    const alerts = screen.getAllByRole('alert').map((alert) => alert.textContent ?? '')
    expect(alerts.some((message) => message.includes('Could not load the accounts.'))).toBe(true)
    expect(alerts.some((message) => message.includes('Could not load the decisions.'))).toBe(true)
    expect(alerts.every((message) => message.includes('Queue unavailable.'))).toBe(true)
  })

  it('shows an error when the score histogram cannot be loaded', () => {
    list = [latestBatch()]
    histogramResult = { isError: true, error: { detail: 'Histogram unavailable.' } }
    view()
    expect(screen.getByRole('alert').textContent).toContain('Could not load the chart.')
    expect(screen.getByRole('alert').textContent).toContain('Histogram unavailable.')
  })

  it('shows totals from batches and single account checks', () => {
    list = [latestBatch()]
    checks = [
      { label: 'likely_spam' },
      { label: 'likely_spam' },
      { label: 'needs_review' },
      { label: 'likely_genuine' },
    ]
    view()
    const totals = screen.getByRole('table', { name: /Accounts by label/ })
    expect(totals.textContent).toContain('Likely spam')
    expect(totals.textContent).toContain('20')
    expect(totals.textContent).toContain('2')
    expect(totals.textContent).toContain('Needs review')
    expect(totals.textContent).toContain('10')
    expect(totals.textContent).toContain('1')
  })

  it('opens the batch queue filtered to spam when a decision is selected', () => {
    list = [latestBatch()]
    view()
    fireEvent.click(screen.getByRole('button', { name: 'Show spam decisions' }))
    expect(screen.getByTestId('location').textContent).toBe('/batch?batch=8&decision=spam')
  })

  it('opens the batch queue filtered to a histogram score range', () => {
    list = [latestBatch()]
    view()
    fireEvent.click(screen.getByRole('button', { name: 'Show high scores' }))
    expect(screen.getByTestId('location').textContent).toBe('/batch?batch=8&min=0.8&max=1')
  })
})
