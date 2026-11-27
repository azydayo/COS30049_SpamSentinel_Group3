// Tests for how the Batch page reads its address: ?batch / ?decision / ?min&max / ?row from the Dashboard, and safe
// fallbacks for bad values. The data hooks and the chart library are replaced by small stand-ins.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { BatchAccount, BatchListItem, BatchQuery } from '../api/types'

const calls: { id: number | undefined; query: BatchQuery }[] = []
const account: BatchAccount = { row: 23, account_ref: 'demo-23', spam_score: 0.98, label: 'likely_spam', top_feature: null, review: null }
const summary = {
  total: 2, scored: 2, counts: { likely_spam: 1, needs_review: 0, likely_genuine: 1 }, reviewed: 0, decisions: { spam: 0, genuine: 0, escalate: 0 },
  model_version: 'v', review_band: { low: 0.75, high: 1 } as { low: number; high: number } | null, expires_at: '2030-01-01T00:00:00Z',
  status: 'done', rejected_rows: [], rejected_total: 0,
}
const histBands: { low: number; high: number }[] = []
const item = (id: number): BatchListItem => ({ ...summary, id, name: `Batch ${id}`, created: '2026-01-01T00:00:00Z' })

vi.mock('../api/hooks', () => ({
  exportBatch: vi.fn(),
  useModel: () => ({ isLoading: false, isError: false, data: { features: [], review_band: { low: 0.35, high: 0.65 } } }),
  useBatches: () => ({ isLoading: false, isError: false, data: [item(1), item(2)] }),
  useBatch: (id: number | undefined, query: BatchQuery) => {
    calls.push({ id, query })
    return { isError: false, data: { summary, accounts: [account], total_matching: 1 } }
  },
  useBatchProgress: () => ({ phase: 'done', scored: 2, total: 2 }),
  useBatchHistogram: () => ({ isError: false, data: { bins: [], total: 0 } }),
  useDeleteBatch: () => ({ mutate: vi.fn(), isPending: false, error: null }),
  useUploadBatch: () => ({ mutate: vi.fn(), isPending: false, error: null, reset: vi.fn() }),
  useReview: () => ({ mutate: vi.fn(), isPending: false, error: null }),
}))
vi.mock('../components/charts/plotly', () => ({
  useChartTheme: () => ({}), baseLayout: () => ({}), axis: () => ({}), plotConfig: {}, Plot: () => null,
}))
// Record the band each histogram is drawn with.
vi.mock('../components/charts/ScoreHistogram', () => ({
  binOfRange: () => -1,
  ScoreHistogram: ({ band }: { band: { low: number; high: number } }) => { histBands.push(band); return null },
}))
vi.mock('../components/Toast', () => ({ useToast: () => ({ show: vi.fn() }) }))
vi.mock('@tanstack/react-query', () => ({ useQueryClient: () => ({ invalidateQueries: vi.fn(), setQueryData: vi.fn() }) }))

import Batch from './Batch'

const show = (entry: string | { pathname: string; search: string; state?: unknown }) =>
  render(<MemoryRouter initialEntries={[entry]}><Batch /></MemoryRouter>)
const last = () => calls[calls.length - 1]

beforeEach(() => { calls.length = 0 })
afterEach(cleanup)

describe('Batch page address', () => {
  it('shows the batch and decision filter from ?batch= and ?decision=', () => {
    show('/batch?batch=2&decision=spam')
    expect(last().id).toBe(2)
    expect(last().query.decision).toBe('spam')
    expect((screen.getByLabelText('Decision') as HTMLSelectElement).value).toBe('spam')
  })
  it('maps ?decision=unreviewed to the not-reviewed filter', () => {
    show('/batch?batch=1&decision=unreviewed')
    expect(last().query.reviewed).toBe(false)
    expect(last().query.decision).toBeUndefined()
  })
  it('opens the review panel for ?row= with the account from router state', async () => {
    show({ pathname: '/batch', search: '?batch=1&row=23', state: { account } })
    await waitFor(() => expect(screen.getByText('Review account demo-23')).toBeTruthy())
  })
  it('falls back safely on bad values', () => {
    show('/batch?batch=abc&min=abc&max=1&decision=weird')
    expect(last().id).toBe(1) // first batch in the list
    expect(last().query.min_score).toBeUndefined()
    expect(last().query.decision).toBeUndefined()
  })
  it('ignores empty ?min= and ?max= instead of reading them as 0', () => {
    show('/batch?batch=1&min=&max=')
    expect(last().query.min_score).toBeUndefined()
    expect(last().query.max_score).toBeUndefined()
  })
  it('applies a score range from ?min= and ?max=', () => {
    show('/batch?batch=1&min=0.9&max=1')
    expect(last().query).toMatchObject({ min_score: 0.9, max_score: 1 })
  })
})

describe('Batch delete dialog', () => {
  it('opens with focus on "Keep batch", the safe choice', () => {
    show('/batch?batch=1')
    fireEvent.click(screen.getByRole('button', { name: 'Delete batch' }))
    expect(document.activeElement?.textContent).toBe('Keep batch')
  })
})

describe('Batch page band', () => {
  it('draws the band the batch was scored with, not the current band, and names it near the queue', () => {
    histBands.length = 0
    show('/batch?batch=1')
    expect(screen.getByText(/Scored with band 0\.75–1\.00/)).toBeTruthy()
    expect(histBands.length).toBeGreaterThan(0)
    expect(histBands.every((b) => b.low === 0.75 && b.high === 1)).toBe(true)
  })
  it('falls back to the current band for a batch not yet claimed', () => {
    histBands.length = 0
    summary.review_band = null
    try {
      show('/batch?batch=1')
      expect(screen.queryByText(/Scored with band/)).toBeNull()
      expect(histBands.every((b) => b.low === 0.35 && b.high === 0.65)).toBe(true)
    } finally {
      summary.review_band = { low: 0.75, high: 1 }
    }
  })
})
