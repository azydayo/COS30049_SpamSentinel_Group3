// Regression tests for the calibration card (R17): the file input is emptied after the browser check so the same file
// can be chosen again, and a suggestion is dropped when another model version becomes active. Data hooks and the CSV
// check are replaced by stand-ins.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const state = vi.hoisted(() => ({
  version: 'v1',
  reset: vi.fn(),
  check: vi.fn(),
  data: undefined as unknown,
}))

vi.mock('../../api/hooks', () => ({
  useModel: () => ({ data: { version: state.version, review_band: { low: 0.35, high: 0.65 }, user_cutoff: null } }),
  useCalibration: () => ({ mutate: vi.fn(), reset: state.reset, isPending: false, error: null, data: state.data }),
  useSettings: () => ({ mutate: vi.fn(), isPending: false, error: null }),
}))
vi.mock('../../lib/csv', () => ({ checkCsvFile: state.check }))
vi.mock('../Toast', () => ({ useToast: () => ({ show: vi.fn() }) }))
vi.mock('../charts/plotly', () => ({ useChartTheme: () => ({}), baseLayout: () => ({}), axis: () => ({}), plotConfig: {}, Plot: () => null }))

import { Calibration } from './Calibration'

const ready = { ok: true, rowCount: 60, missingColumns: [], rowErrors: [], rejectedTotal: 0, preview: [], columns: [], fileError: null }
const file = () => new File(['a,label\n1,0\n'], 'labelled.csv', { type: 'text/csv' })

beforeEach(() => {
  state.version = 'v1'
  state.reset.mockClear()
  state.check.mockReset().mockResolvedValue(ready)
  state.data = undefined
})
afterEach(cleanup)

describe('Calibration', () => {
  it('empties the file input once the file is checked, so choosing the same file again re-runs the check', async () => {
    render(<Calibration features={[]} />)
    const input = screen.getByLabelText('Choose a labelled CSV file') as HTMLInputElement
    // Record what the component writes to the input's value (jsdom keeps file inputs' value read-only otherwise).
    const writes: string[] = []
    Object.defineProperty(input, 'value', { configurable: true, get: () => '', set: (v: string) => { writes.push(v) } })

    fireEvent.change(input, { target: { files: [file()] } })
    await waitFor(() => expect(screen.getByText(/labelled\.csv: 60 rows ready/)).toBeTruthy())
    expect(writes).toContain('')

    fireEvent.change(input, { target: { files: [file()] } })
    await waitFor(() => expect(state.check).toHaveBeenCalledTimes(2))
  })

  it('drops the suggestion when another model version becomes active, but not on first render or a refetch', () => {
    const view = render(<Calibration features={[]} />)
    expect(state.reset).not.toHaveBeenCalled()

    view.rerender(<Calibration features={[]} />) // same version (for example after saving a cutoff)
    expect(state.reset).not.toHaveBeenCalled()

    state.version = 'v2'
    view.rerender(<Calibration features={[]} />)
    expect(state.reset).toHaveBeenCalledTimes(1)
  })

  it('shows the rates for both labels, the cutoff itself in precise words, and a warning for an unreachable label', () => {
    state.data = {
      suggested_cutoff: 0.9, false_alarm_rate: 0.08, tpr: 0.7, n: 120, meets_target: true,
      review_band: { low: 0.75, high: 1 },
      labelled_spam: { threshold: 1, false_alarm_rate: 0, tpr: 0 },
      flagged_or_review: { threshold: 0.75, false_alarm_rate: 0.12, tpr: 0.8 },
      warnings: ['No account can be labelled likely spam at this cutoff.'],
      curve: [], rejected_rows: [], rejected_total: 0,
    }
    render(<Calibration features={[]} />)
    expect(screen.getByText('Labelled likely spam')).toBeTruthy()
    expect(screen.getByText(/score above 1\.00: 0% of genuine accounts, 0% of spam accounts/)).toBeTruthy()
    expect(screen.getByText('Labelled spam or sent to a person')).toBeTruthy()
    expect(screen.getByText(/score 0\.75 or more: 12% of genuine accounts, 80% of spam accounts/)).toBeTruthy()
    expect(screen.getByText(/At the cutoff itself, 8% of genuine accounts score at or above it/)).toBeTruthy()
    expect(screen.getByText('No account can be labelled likely spam at this cutoff.')).toBeTruthy()
  })
})
