import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const state = vi.hoisted(() => ({
  metrics: {
    isLoading: false,
    isError: false,
    error: null as null | { detail: string },
    data: {
      scores: {
        lodo: {
          cresci: { f1_macro: 0.775 },
          fox8: { f1_macro: 0.645 },
          honeypot: { f1_macro: 0.787 },
        },
      },
    } as null | { scores: Record<string, Record<string, { f1_macro?: number }>> },
  },
  model: {
    data: { review_band: { low: 0.35, high: 0.65 } } as null | { review_band: { low: number; high: number } },
  },
}))

vi.mock('../api/hooks', () => ({
  useMetrics: () => state.metrics,
  useModel: () => state.model,
}))

vi.mock('../components/charts/SourceDotPlot', () => ({
  sourceName: (source: string) => {
    const names: Record<string, string> = { cresci: 'Cresci', fox8: 'fox8', honeypot: 'Honeypot' }
    return names[source.toLowerCase()] ?? source
  },
}))

import Help from './Help'

beforeEach(() => {
  state.metrics.isLoading = false
  state.metrics.isError = false
  state.metrics.error = null
  state.metrics.data = {
    scores: {
      lodo: {
        cresci: { f1_macro: 0.775 },
        fox8: { f1_macro: 0.645 },
        honeypot: { f1_macro: 0.787 },
      },
    },
  }
  state.model.data = { review_band: { low: 0.35, high: 0.65 } }
})

afterEach(cleanup)

describe('Help page', () => {
  it('shows the page heading and introduction', () => {
    render(<Help />)

    expect(screen.getByRole('heading', { level: 1, name: 'Help' })).toBeTruthy()
    expect(screen.getByText(/Plain answers about what SpamSentinel shows and what it does not/)).toBeTruthy()
  })

  it('explains that the score is a ranking aid and not a final verdict', () => {
    render(<Help />)

    expect(screen.getByRole('heading', { level: 2, name: 'What the score means' })).toBeTruthy()
    expect(screen.getByText(/It is a ranking aid, not a verdict/)).toBeTruthy()
    expect(screen.getByText(/You make the final decision/)).toBeTruthy()
  })

  it('shows the review band and explains its labels', () => {
    render(<Help />)

    expect(screen.getByRole('heading', { level: 2, name: 'The review band' })).toBeTruthy()
    expect(screen.getByRole('img', { name: 'Review band from 0.35 to 0.65' })).toBeTruthy()
    expect(screen.getByText(/Accounts inside it are labelled Needs review/)).toBeTruthy()
  })

  it('shows a loading message while the scores are loading', () => {
    state.metrics.isLoading = true
    state.metrics.data = null
    render(<Help />)

    expect(screen.getByRole('status').textContent).toBe('Loading the scores...')
  })

  it('shows unseen-community scores from the metrics response', () => {
    render(<Help />)

    expect(screen.getByText('Cresci: 0.775')).toBeTruthy()
    expect(screen.getByText('fox8: 0.645')).toBeTruthy()
    expect(screen.getByText('Honeypot: 0.787')).toBeTruthy()
  })

  it('shows an error when the scores cannot be loaded', () => {
    state.metrics.isError = true
    state.metrics.error = { detail: 'Metrics unavailable.' }
    state.metrics.data = null
    render(<Help />)

    expect(screen.getByRole('alert').textContent).toContain('Could not load the scores.')
    expect(screen.getByRole('alert').textContent).toContain('Metrics unavailable.')
  })

  it('explains that pasted tweets are only an approximation of full account histories', () => {
    render(<Help />)

    expect(screen.getByRole('heading', { level: 2, name: 'Pasted tweets only approximate the training data' })).toBeTruthy()
    expect(screen.getByText(/training data was built from full account histories/)).toBeTruthy()
  })

  it('explains what data is kept and when batches are deleted', () => {
    render(<Help />)

    expect(screen.getByRole('heading', { level: 2, name: 'What the app keeps' })).toBeTruthy()
    expect(screen.getByText(/deleted at the first request after they are 24 hours old, and at server start/)).toBeTruthy()
    expect(screen.getByText(/It never keeps the text you pasted/)).toBeTruthy()
  })

  it('lists the CSV format requirements', () => {
    render(<Help />)

    expect(screen.getByRole('heading', { level: 2, name: 'The CSV format' })).toBeTruthy()
    expect(screen.getByText(/UTF-8 text, separated by commas or semicolons, up to 4 MB/)).toBeTruthy()
    const section = screen.getByRole('heading', { level: 2, name: 'The CSV format' }).closest('section')
    expect(section?.textContent).toContain('account_ref')
    expect(section?.textContent).toContain('label column: 0 for genuine, 1 for spam')
  })

  it('explains how a new model becomes active', () => {
    render(<Help />)

    expect(screen.getByRole('heading', { level: 2, name: 'How a better model goes live' })).toBeTruthy()
    expect(screen.getByText(/an admin can make it the active version on the Insights page/)).toBeTruthy()
  })
})
