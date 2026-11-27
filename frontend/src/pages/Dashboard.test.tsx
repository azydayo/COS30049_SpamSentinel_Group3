// Tests for the Dashboard page: the empty state, and that nothing but the batch list is asked while a batch is scoring.
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { BatchListItem } from '../api/types'

let list: BatchListItem[] = []
const batchCalls: { id: number | undefined; enabled?: boolean }[] = []
const progressCalls: { id: number | undefined; active: boolean }[] = []
const histCalls: { enabled: boolean }[] = []
const summary = {
  total: 10, scored: 4, counts: { likely_spam: 3, needs_review: 0, likely_genuine: 1 }, reviewed: 0, decisions: { spam: 0, genuine: 0, escalate: 0 },
  model_version: 'v', review_band: null, expires_at: '2030-01-01T00:00:00Z', status: 'scoring', rejected_rows: [], rejected_total: 0,
}

vi.mock('../api/hooks', () => ({
  useModel: () => ({ data: { review_band: { low: 0.35, high: 0.65 } } }),
  useBatches: () => ({ isLoading: false, isError: false, data: list }),
  usePredictions: () => ({ isLoading: false, isError: false, data: [] }),
  useBatch: (id: number | undefined, _q: unknown, o: { enabled?: boolean } = {}) => { batchCalls.push({ id, enabled: o.enabled }); return { isError: false, data: undefined } },
  useBatchProgress: (id: number | undefined, active: boolean) => { progressCalls.push({ id, active }); return { phase: 'idle' } },
  useBatchHistogram: (_id: number | undefined, enabled: boolean) => { histCalls.push({ enabled }); return { isError: false, data: undefined } },
}))
vi.mock('../components/charts/plotly', () => ({
  useChartTheme: () => ({}), baseLayout: () => ({}), axis: () => ({}), plotConfig: {}, Plot: () => null,
}))

import Dashboard from './Dashboard'

const view = () => render(<MemoryRouter><Dashboard /></MemoryRouter>)
beforeEach(() => { batchCalls.length = 0; progressCalls.length = 0; histCalls.length = 0 })
afterEach(cleanup)

describe('Dashboard', () => {
  it('shows the empty state with a link when there are no batches', () => {
    list = []
    view()
    expect(screen.getByText('Upload a batch to see your queue here.')).toBeTruthy()
    expect((screen.getByRole('link', { name: 'Go to Batch triage' }) as HTMLAnchorElement).getAttribute('href')).toBe('/batch')
  })
  it('warns that figures are partial and asks for nothing else while the latest batch is scoring', () => {
    list = [{ ...summary, id: 5, name: 'Fresh', created: '2026-02-01T00:00:00Z' }]
    view()
    expect(screen.getAllByText('Still scoring: figures are partial.').length).toBe(3)
    expect(batchCalls.every((c) => c.enabled === false)).toBe(true)
    expect(histCalls.every((c) => c.enabled === false)).toBe(true)
  })
  it('opens the progress stream for a pending latest batch, but not for a scoring or done one', () => {
    for (const [status, expected] of [['pending', true], ['scoring', false], ['done', false]] as const) {
      progressCalls.length = 0
      list = [{ ...summary, status, id: 7, name: 'B', created: '2026-02-01T00:00:00Z' }]
      view()
      expect(progressCalls.some((c) => c.active && c.id === 7), status).toBe(expected)
      cleanup()
    }
  })
})
