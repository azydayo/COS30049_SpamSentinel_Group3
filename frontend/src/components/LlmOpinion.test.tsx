// Tests for the LLM second-opinion card on Check account: what it says in each server state, that asking sends the
// same profile and tweets, and how it compares the LLM's label with the main model's. The LLM calls are stand-ins.
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { LlmOpinion as Opinion, LlmStatus, PredictionRequest } from '../api/types'

const llm = vi.hoisted(() => ({
  status: null as LlmStatus | null,
  score: { ask: vi.fn(), data: null as Opinion | null, error: null as { detail: string } | null, pending: false },
}))
vi.mock('../api/llm', () => ({ useLlmStatus: () => llm.status, useLlmScore: () => llm.score }))
vi.mock('./charts/ScoreBar', () => ({ ScoreBar: () => null }))

import { LlmOpinion } from './LlmOpinion'

const request: PredictionRequest = {
  mode: 'profile',
  profile: { screen_name: 'a', followers: 1, following: 1, posts: 1, bio: 'Coffee' },
  tweets: [{ text: 'hello', repost: false }],
}
const status = (state: LlmStatus['state'], reason: string | null = null): LlmStatus => ({
  state, available: ['not_loaded', 'loading', 'ready'].includes(state), reason, model: 'Qwen2.5-3B-Instruct fine-tuned',
})
const opinion = (label: Opinion['label'], spam_score: number): Opinion => ({
  spam_score, label, review_band: { low: 0.35, high: 0.65 }, tweets_read: 10, ms: 380, model: 'Qwen2.5-3B-Instruct fine-tuned',
})

beforeEach(() => {
  llm.status = status('ready')
  llm.score = { ask: vi.fn(), data: null, error: null, pending: false }
})
afterEach(cleanup)

describe('LlmOpinion', () => {
  it('explains that it needs a profile and tweets when the check had none', () => {
    render(<LlmOpinion request={null} mainLabel="likely_spam" />)
    expect(screen.getByText(/reads the bio and tweets/)).toBeTruthy()
    expect(screen.queryByRole('button')).toBeNull()
  })

  it('says it is checking while the status loads', () => {
    llm.status = null
    render(<LlmOpinion request={request} mainLabel="likely_spam" />)
    expect(screen.getByRole('status').textContent).toMatch(/Checking whether the LLM is available/)
  })

  it('shows why the LLM is unavailable and offers no button', () => {
    llm.status = status('unavailable', 'No CUDA GPU was found; the LLM needs one.')
    render(<LlmOpinion request={request} mainLabel="likely_spam" />)
    expect(screen.getByText(/No CUDA GPU was found; the LLM needs one\./)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Ask the LLM' })).toBeNull()
  })

  it('says when the LLM is still loading onto the GPU', () => {
    llm.status = status('loading')
    render(<LlmOpinion request={request} mainLabel="likely_spam" />)
    expect(screen.getByText(/loading onto the GPU/)).toBeTruthy()
  })

  it('sends the same profile and tweets when asked', () => {
    render(<LlmOpinion request={request} mainLabel="likely_spam" />)
    fireEvent.click(screen.getByRole('button', { name: 'Ask the LLM' }))
    expect(llm.score.ask).toHaveBeenCalledWith(request)
  })

  it('shows that it is reading while the request runs', () => {
    llm.score.pending = true
    render(<LlmOpinion request={request} mainLabel="likely_spam" />)
    const button = screen.getByRole('button', { name: 'The LLM is reading...' }) as HTMLButtonElement
    expect(button.disabled).toBe(true)
  })

  it('shows the LLM score and that it agrees', () => {
    llm.score.data = opinion('likely_spam', 0.91)
    render(<LlmOpinion request={request} mainLabel="likely_spam" />)
    expect(screen.getByText('LLM spam score 0.91')).toBeTruthy()
    expect(screen.getByText('Likely spam')).toBeTruthy()
    expect(screen.getByText('Agrees with the main model.')).toBeTruthy()
    expect(screen.getByText(/Read the bio and the first 10 tweets/)).toBeTruthy()
  })

  it('flags a disagreement for a person to look at', () => {
    llm.score.data = opinion('likely_genuine', 0.08)
    render(<LlmOpinion request={request} mainLabel="likely_spam" />)
    expect(screen.getByText('Disagrees with the main model: a person should look at this account.')).toBeTruthy()
  })

  it('shows a server error', () => {
    llm.score.error = { detail: 'The LLM failed to load (OutOfMemoryError).' }
    render(<LlmOpinion request={request} mainLabel="likely_spam" />)
    expect(screen.getByRole('alert').textContent).toBe('The LLM failed to load (OutOfMemoryError).')
  })
})
