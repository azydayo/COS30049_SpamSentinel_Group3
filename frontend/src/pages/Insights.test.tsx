import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const state = vi.hoisted(() => ({
  model: { isLoading: false, isError: false, error: null as unknown, data: undefined as unknown },
  models: { isLoading: false, isError: false, error: null as unknown, data: undefined as unknown },
  metrics: { isLoading: false, isError: false, error: null as unknown, data: undefined as unknown },
  user: { username: 'moderator', isAdmin: true } as { username: string; isAdmin: boolean } | null,
}))

vi.mock('../api/hooks', () => ({
  useModel: () => state.model,
  useModels: () => state.models,
  useMetrics: () => state.metrics,
}))

vi.mock('../auth/AuthProvider', () => ({
  useAuth: () => ({ user: state.user }),
}))

vi.mock('../components/charts/SourceDotPlot', () => ({
  SourceDotPlot: ({ scores }: { scores: unknown }) => (
    <div data-testid="source-dot-plot">{JSON.stringify(scores)}</div>
  ),
}))

vi.mock('../components/insights/ModelVersions', () => ({
  ModelVersions: ({ versions, isAdmin }: { versions: { id: string }[]; isAdmin: boolean }) => (
    <div data-testid="model-versions">
      <span>{versions.map((version) => version.id).join(',')}</span>
      <span>{String(isAdmin)}</span>
    </div>
  ),
}))

vi.mock('../components/insights/Calibration', () => ({
  Calibration: ({ features }: { features: { name: string }[] }) => (
    <div data-testid="calibration">{features.map((feature) => feature.name).join(',')}</div>
  ),
}))

import Insights from './Insights'

const scores = {
  heldout: {
    cresci: { f1_macro: 0.94, tpr: 0.95, tnr: 0.93, roc_auc: 0.98 },
    fox8: { f1_macro: 0.93, tpr: 0.96, tnr: 0.89, roc_auc: 0.97 },
  },
  lodo: {
    cresci: { f1_macro: 0.775, tpr: 0.81, tnr: 0.74, roc_auc: 0.85 },
    fox8: { f1_macro: 0.645, tpr: 0.68, tnr: 0.61, roc_auc: 0.72 },
  },
}

const features = [
  { name: 'followers_count', category: 'profile', unit: 'accounts', description: 'Followers', integer: true, binary: false, valid_range: { min: 0, max: null }, typical_range: { p01: 0, p99: 10000 }, train_median: 150 },
  { name: 'statuses_count', category: 'profile', unit: 'posts', description: 'Posts', integer: true, binary: false, valid_range: { min: 0, max: null }, typical_range: { p01: 0, p99: 100000 }, train_median: 500 },
]

const versions = [
  { id: 'a2-final', file: 'spamsentinel_final.joblib', model_name: 'LogisticRegression', created: '2026-11-26T00:00:00Z', n_features: 38, status: 'passed', reasons: [], scores, active: true },
  { id: 'a2-tuned', file: 'a2-tuned.joblib', model_name: 'LogisticRegressionTuned', created: '2026-11-27T00:00:00Z', n_features: 38, status: 'passed', reasons: [], scores, active: false },
]

function setReadyState() {
  state.model = {
    isLoading: false,
    isError: false,
    error: null,
    data: { version: 'a2-final', model_name: 'LogisticRegression', features, review_band: { low: 0.35, high: 0.65 }, threshold: 0.5, user_cutoff: null },
  }
  state.models = { isLoading: false, isError: false, error: null, data: versions }
  state.metrics = { isLoading: false, isError: false, error: null, data: { version: 'a2-final', scores } }
  state.user = { username: 'moderator', isAdmin: true }
}

beforeEach(setReadyState)
afterEach(cleanup)

describe('Insights page', () => {
  it('shows the page heading and introduction', () => {
    render(<Insights />)
    expect(screen.getByRole('heading', { name: 'Insights' })).toBeTruthy()
    expect(screen.getByText(/See how well the model works on each community/)).toBeTruthy()
  })

  it('shows a loading message while model scores or versions are loading', () => {
    state.metrics = { ...state.metrics, isLoading: true, data: undefined }
    render(<Insights />)
    expect(screen.getByRole('status').textContent).toBe('Loading the model scores...')
  })

  it('shows the active model details and its source scores', () => {
    render(<Insights />)
    expect(screen.getByText('a2-final')).toBeTruthy()
    expect(screen.getByText('LogisticRegression')).toBeTruthy()
    expect(screen.getByText('38')).toBeTruthy()
    expect(screen.getByTestId('source-dot-plot').textContent).toContain('cresci')
    expect(screen.getByText(/uses the deployed model's 38 features/)).toBeTruthy()
  })

  it('passes model versions, admin access and feature details to the page sections', () => {
    render(<Insights />)
    expect(screen.getByTestId('model-versions').textContent).toContain('a2-final,a2-tuned')
    expect(screen.getByTestId('model-versions').textContent).toContain('true')
    expect(screen.getByTestId('calibration').textContent).toBe('followers_count,statuses_count')
  })

  it('does not give model administration access to a regular user', () => {
    state.user = { username: 'reviewer', isAdmin: false }
    render(<Insights />)
    expect(screen.getByTestId('model-versions').textContent).toContain('false')
  })

  it('shows an error when model metrics cannot be loaded', () => {
    state.metrics = { isLoading: false, isError: true, error: { detail: 'Metrics unavailable.' }, data: undefined }
    render(<Insights />)
    expect(screen.getByRole('alert').textContent).toContain('Could not load the model scores.')
    expect(screen.getByRole('alert').textContent).toContain('Metrics unavailable.')
  })

  it('shows an error when model versions cannot be loaded', () => {
    state.models = { isLoading: false, isError: true, error: { detail: 'Versions unavailable.' }, data: undefined }
    render(<Insights />)
    expect(screen.getByRole('alert').textContent).toContain('Could not load the model versions.')
    expect(screen.getByRole('alert').textContent).toContain('Versions unavailable.')
  })

  it('shows an error when the model description cannot be loaded', () => {
    state.model = { isLoading: false, isError: true, error: { detail: 'Model description unavailable.' }, data: undefined }
    render(<Insights />)
    expect(screen.getByRole('alert').textContent).toContain('calibration is unavailable.')
    expect(screen.getByRole('alert').textContent).toContain('Model description unavailable.')
    expect(screen.queryByTestId('calibration')).toBeNull()
  })

  it('shows the empty model version section when no versions are returned', () => {
    state.models = { isLoading: false, isError: false, error: null, data: [] }
    render(<Insights />)
    expect(screen.getByTestId('model-versions').textContent).toContain('true')
  })

  it('shows source scores even when no version is marked active', () => {
    state.models = { isLoading: false, isError: false, error: null, data: versions.map((version) => ({ ...version, active: false })) }
    render(<Insights />)
    expect(screen.getByTestId('source-dot-plot')).toBeTruthy()
    expect(screen.getByText(/uses the deployed model's features/)).toBeTruthy()
  })
})
