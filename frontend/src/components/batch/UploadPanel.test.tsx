import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { FeatureMeta } from '../../api/types'
import type { CsvCheck } from '../../lib/csv'

const state = vi.hoisted(() => ({
  checkCsvFile: vi.fn(),
  upload: {
    mutate: vi.fn(),
    reset: vi.fn(),
    isPending: false,
    error: null as { detail: string; rows?: { row: number; field: string; detail: string }[] } | null,
  },
}))

vi.mock('../../api/hooks', () => ({
  useUploadBatch: () => state.upload,
}))

vi.mock('../../lib/csv', () => ({
  checkCsvFile: state.checkCsvFile,
}))

import { UploadPanel } from './UploadPanel'

const FEATURES: FeatureMeta[] = [
  {
    name: 'followers_count',
    category: 'profile',
    unit: 'accounts',
    description: 'Number of followers',
    integer: true,
    binary: false,
    valid_range: { min: 0, max: null },
    typical_range: { p01: 0, p99: 1000 },
    train_median: 100,
  },
  {
    name: 'statuses_count',
    category: 'profile',
    unit: 'posts',
    description: 'Total posts',
    integer: true,
    binary: false,
    valid_range: { min: 0, max: null },
    typical_range: { p01: 0, p99: 5000 },
    train_median: 500,
  },
]

const VALID_CHECK: CsvCheck = {
  ok: true,
  rowCount: 1,
  missingColumns: [],
  rowErrors: [],
  rejectedTotal: 0,
  preview: [{ followers_count: '10', statuses_count: '25' }],
  columns: ['followers_count', 'statuses_count'],
  fileError: null,
}

function makeFile(name = 'sample.csv') {
  return new File(['followers_count,statuses_count\n10,25\n'], name, { type: 'text/csv' })
}

function chooseFile(file: File) {
  fireEvent.change(screen.getByLabelText('Drop a CSV file here, or choose one'), {
    target: { files: [file] },
  })
}

function renderPanel(onUploaded = vi.fn()) {
  return { onUploaded, ...render(<UploadPanel features={FEATURES} onUploaded={onUploaded} />) }
}

beforeEach(() => {
  vi.clearAllMocks()
  state.checkCsvFile.mockReset()
  state.upload.mutate.mockReset()
  state.upload.reset.mockReset()
  state.upload.isPending = false
  state.upload.error = null
  state.checkCsvFile.mockResolvedValue(VALID_CHECK)
})

afterEach(cleanup)

describe('UploadPanel', () => {
  it('shows the CSV upload section and keeps the button disabled before a file is chosen', () => {
    renderPanel()

    expect(screen.getByRole('heading', { name: 'Add a batch' })).toBeTruthy()
    expect(screen.getByLabelText('Drop a CSV file here, or choose one')).toBeTruthy()
    expect((screen.getByRole('button', { name: 'Upload and score' }) as HTMLButtonElement).disabled).toBe(true)
  })

  it('checks a valid CSV and shows the preview', async () => {
    const file = makeFile()
    renderPanel()

    chooseFile(file)

    expect(await screen.findByText('sample.csv: 1 account ready to score.')).toBeTruthy()
    expect(screen.getByRole('region', { name: 'Preview of the first rows' })).toBeTruthy()
    expect(screen.getByRole('columnheader', { name: 'followers_count' })).toBeTruthy()
    expect(screen.getByRole('cell', { name: '10' })).toBeTruthy()
    expect((screen.getByRole('button', { name: 'Upload and score' }) as HTMLButtonElement).disabled).toBe(false)
    expect(state.checkCsvFile).toHaveBeenCalledWith(file, ['followers_count', 'statuses_count'], FEATURES)
  })

  it('shows missing feature columns and does not allow the upload', async () => {
    state.checkCsvFile.mockResolvedValueOnce({
      ...VALID_CHECK,
      ok: false,
      rowCount: 0,
      missingColumns: ['statuses_count'],
      preview: [],
    })
    renderPanel()

    chooseFile(makeFile())

    expect((await screen.findByRole('alert')).textContent).toContain('Missing column: statuses_count.')
    expect((screen.getByRole('button', { name: 'Upload and score' }) as HTMLButtonElement).disabled).toBe(true)
    expect(state.upload.mutate).not.toHaveBeenCalled()
  })

  it('shows a file error and does not allow the upload', async () => {
    state.checkCsvFile.mockResolvedValueOnce({
      ...VALID_CHECK,
      ok: false,
      rowCount: 0,
      fileError: 'Choose a .csv file.',
      preview: [],
    })
    renderPanel()

    chooseFile(makeFile('notes.txt'))

    expect((await screen.findByRole('alert')).textContent).toContain('Choose a .csv file.')
    expect((screen.getByRole('button', { name: 'Upload and score' }) as HTMLButtonElement).disabled).toBe(true)
  })

  it('shows row problems but allows valid rows to be uploaded', async () => {
    state.checkCsvFile.mockResolvedValueOnce({
      ...VALID_CHECK,
      rowCount: 1,
      rowErrors: [{ row: 3, field: 'followers_count', detail: "Feature 'followers_count' must be a whole number." }],
      rejectedTotal: 1,
    })
    renderPanel()

    chooseFile(makeFile())

    expect(await screen.findByText(/1 account ready to score/)).toBeTruthy()
    expect(screen.getByRole('list', { name: 'Row problems' }).textContent).toContain('Row 3, followers_count')
    expect((screen.getByRole('button', { name: 'Upload and score' }) as HTMLButtonElement).disabled).toBe(false)
  })

  it('does not allow an upload when the CSV has no valid rows', async () => {
    state.checkCsvFile.mockResolvedValueOnce({
      ...VALID_CHECK,
      ok: false,
      rowCount: 0,
      rowErrors: [{ row: 2, field: 'followers_count', detail: 'Must be a number.' }],
      rejectedTotal: 1,
      preview: [{ followers_count: 'bad', statuses_count: '25' }],
    })
    renderPanel()

    chooseFile(makeFile())

    expect(await screen.findByText('sample.csv: no valid rows, so nothing can be scored. 1 problem found; rows with problems are skipped.')).toBeTruthy()
    expect((screen.getByRole('button', { name: 'Upload and score' }) as HTMLButtonElement).disabled).toBe(true)
  })

  it('uploads the selected file', async () => {
    const file = makeFile()
    renderPanel()

    chooseFile(file)
    await screen.findByText('sample.csv: 1 account ready to score.')
    fireEvent.click(screen.getByRole('button', { name: 'Upload and score' }))

    expect(state.upload.mutate).toHaveBeenCalledWith(file, expect.objectContaining({ onSuccess: expect.any(Function) }))
  })

  it('clears the file and calls onUploaded after a successful upload', async () => {
    const file = makeFile()
    const onUploaded = vi.fn()
    state.upload.mutate.mockImplementation((_file: File, options?: { onSuccess?: (result: { id: number }) => void }) => {
      options?.onSuccess?.({ id: 42 })
    })
    renderPanel(onUploaded)

    chooseFile(file)
    await screen.findByText('sample.csv: 1 account ready to score.')
    fireEvent.click(screen.getByRole('button', { name: 'Upload and score' }))

    await waitFor(() => expect(onUploaded).toHaveBeenCalledWith(42))
    expect((screen.getByLabelText('Drop a CSV file here, or choose one') as HTMLInputElement).value).toBe('')
    expect((screen.getByRole('button', { name: 'Upload and score' }) as HTMLButtonElement).disabled).toBe(true)
  })

  it('shows an upload error and any row details returned by the server', () => {
    state.upload.error = {
      detail: 'The file could not be processed.',
      rows: [{ row: 4, field: 'statuses_count', detail: 'Must be a whole number.' }],
    }
    renderPanel()

    expect(screen.getByRole('alert').textContent).toContain('The file could not be processed.')
    expect(screen.getByRole('list', { name: 'Row problems' }).textContent).toContain('Row 4, statuses_count')
  })

  it('shows the uploading state and disables the button while a request is pending', async () => {
    state.upload.isPending = true
    renderPanel()
    chooseFile(makeFile())

    await screen.findByText('sample.csv: 1 account ready to score.')
    expect((screen.getByRole('button', { name: 'Uploading...' }) as HTMLButtonElement).disabled).toBe(true)
  })

  it('resets the previous upload state when a new file is selected', async () => {
    const firstFile = makeFile('first.csv')
    const secondFile = makeFile('second.csv')
    renderPanel()

    chooseFile(firstFile)
    await screen.findByText('first.csv: 1 account ready to score.')
    chooseFile(secondFile)

    await screen.findByText('second.csv: 1 account ready to score.')
    expect(state.upload.reset).toHaveBeenCalled()
    expect(state.checkCsvFile).toHaveBeenLastCalledWith(secondFile, ['followers_count', 'statuses_count'], FEATURES)
  })
})
