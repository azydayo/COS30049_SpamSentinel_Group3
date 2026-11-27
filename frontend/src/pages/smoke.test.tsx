// Smoke tests (spec 5.9): the Check, Insights, Help and Sign-in pages each render their heading with the data hooks
// replaced by stand-ins (as in Dashboard.test.tsx) and the chart library stubbed out.
import { cleanup, render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'

const feature = {
  name: 'followers_count', category: 'profile', unit: 'accounts', description: 'Followers', integer: true, binary: false,
  valid_range: { min: 0, max: null }, typical_range: { p01: 0, p99: 1000 }, train_median: 100,
}
const model = {
  version: 'a2-final', model_name: 'LogisticRegression', features: [feature], reference: {},
  review_band: { low: 0.35, high: 0.65 }, threshold: 0.5, user_cutoff: null,
}
const scores = { heldout: { cresci: { accuracy: 0.9, tpr: 0.9, tnr: 0.9, f1_macro: 0.9, roc_auc: 0.95 } }, lodo: { cresci: { accuracy: 0.8, tpr: 0.8, tnr: 0.8, f1_macro: 0.8, roc_auc: 0.85 } } }
const idle = { mutate: vi.fn(), reset: vi.fn(), isPending: false, error: null, data: undefined }

vi.mock('../api/hooks', () => ({
  useModel: () => ({ isLoading: false, isError: false, data: model }),
  useModels: () => ({ isLoading: false, isError: false, data: [{ id: 'a2-final', file: 'f.joblib', model_name: 'LogisticRegression', created: '2026-10-31', n_features: 38, status: 'passed', reasons: [], scores, active: true }] }),
  useMetrics: () => ({ isLoading: false, isError: false, data: { version: 'a2-final', scores } }),
  useSamples: () => ({ isLoading: false, isError: false, data: [] }),
  useHealth: () => ({ isError: false, data: { status: 'ok', model_loaded: true } }),
  useCheck: () => idle,
  useCalibration: () => idle,
  useSettings: () => idle,
  useSwitchModel: () => idle,
}))
vi.mock('../components/charts/plotly', () => ({
  useChartTheme: () => ({}), baseLayout: () => ({}), axis: () => ({}), plotConfig: {}, Plot: () => null,
}))
vi.mock('../components/Toast', () => ({ useToast: () => ({ show: vi.fn() }) }))
vi.mock('../auth/AuthProvider', () => ({
  useAuth: () => ({ user: null, signIn: vi.fn(), register: vi.fn(), signOut: vi.fn() }),
}))

import Check from './Check'
import Help from './Help'
import Insights from './Insights'
import { SignIn } from './SignIn'

const view = (page: ReactNode) => render(<MemoryRouter>{page}</MemoryRouter>)
afterEach(cleanup)

describe('page smoke tests', () => {
  it('renders Check', () => {
    view(<Check />)
    expect(screen.getByRole('heading', { level: 1, name: 'Check account' })).toBeTruthy()
  })
  it('renders Insights with the active version\'s feature count', () => {
    view(<Insights />)
    expect(screen.getByRole('heading', { level: 1, name: 'Insights' })).toBeTruthy()
    expect(screen.getByText(/deployed model's 38 features/)).toBeTruthy()
  })
  it('renders Help with the retention wording', () => {
    view(<Help />)
    expect(screen.getByRole('heading', { level: 1, name: 'Help' })).toBeTruthy()
    expect(screen.getByText(/deleted at the first request after they are 24 hours old, and at server start/)).toBeTruthy()
  })
  it('renders Sign in', () => {
    view(<SignIn />)
    expect(screen.getByRole('heading', { level: 1, name: 'Sign in to SpamSentinel' })).toBeTruthy()
  })
})
