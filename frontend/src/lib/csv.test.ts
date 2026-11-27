// Tests for checkCsvFile: the browser-side CSV check must accept and reject exactly what the server's parse_csv does.
import { describe, expect, it } from 'vitest'
import type { FeatureMeta } from '../api/types'
import { checkCsvFile, MAX_CSV_BYTES } from './csv'

const FEATURES = ['followers', 'ratio', 'verified']
const csv = (text: string, name = 'accounts.csv') => new File([text], name, { type: 'text/csv' })
const meta = (name: string, extra: Partial<FeatureMeta> = {}): FeatureMeta => ({
  name, category: 'profile', unit: '', description: '', integer: false, binary: false,
  valid_range: { min: null, max: null }, typical_range: { p01: 0, p99: 1 }, train_median: 0, ...extra,
})
const META = [
  meta('followers', { integer: true, valid_range: { min: 0, max: null } }),
  meta('ratio', { valid_range: { min: 0, max: 1 } }),
  meta('verified', { binary: true, integer: true }),
]

describe('checkCsvFile: file level', () => {
  it('refuses a file that is not .csv', async () => {
    const r = await checkCsvFile(csv('followers,ratio,verified\n1,0.5,0\n', 'accounts.txt'), FEATURES)
    expect(r.ok).toBe(false)
    expect(r.fileError).toMatch(/\.csv/i)
  })

  it('refuses a file one byte over 4 MB, and accepts one of exactly 4 MB', async () => {
    const header = 'followers,ratio,verified\n'
    const row = '1,0.5,0\n'
    const pad = (n: number) => header + row + ' '.repeat(n - header.length - row.length)
    const big = await checkCsvFile(new File([pad(MAX_CSV_BYTES + 1)], 'big.csv'), FEATURES)
    expect(big.ok).toBe(false)
    expect(big.fileError).toMatch(/4 MB/)
    const exact = await checkCsvFile(new File([pad(MAX_CSV_BYTES)], 'exact.csv'), FEATURES)
    expect(exact.fileError).toBeNull()
    expect(exact.ok).toBe(true)
  })

  it('refuses text that is not UTF-8', async () => {
    const bad = new File([new Uint8Array([0x66, 0xe9, 0x0a])], 'latin1.csv')
    const r = await checkCsvFile(bad, FEATURES)
    expect(r.ok).toBe(false)
    expect(r.fileError).toMatch(/UTF-8/)
  })

  it('refuses a file with no header row', async () => {
    const r = await checkCsvFile(csv('\n\n'), FEATURES)
    expect(r.ok).toBe(false)
    expect(r.fileError).toMatch(/header/i)
  })

  it('lists every missing column', async () => {
    const r = await checkCsvFile(csv('followers\n1\n'), FEATURES)
    expect(r.ok).toBe(false)
    expect(r.missingColumns).toEqual(['ratio', 'verified'])
  })
})

describe('checkCsvFile: reading rows', () => {
  it('reads a BOM and a semicolon delimiter, with decimal commas', async () => {
    const r = await checkCsvFile(csv('\uFEFFfollowers;ratio;verified\n12;0,25;1\n', 'eu.csv'), FEATURES)
    expect(r.missingColumns).toEqual([])
    expect(r.rowErrors).toEqual([])
    expect(r.rowCount).toBe(1)
    expect(r.ok).toBe(true)
  })

  it('accepts thousands grouping in a comma file when quoted', async () => {
    const r = await checkCsvFile(csv('followers,ratio,verified\n"1,234",0.5,0\n"1,234,567.5",0.5,0\n'), FEATURES)
    expect(r.rowErrors).toEqual([])
    expect(r.rowCount).toBe(2)
  })

  it('rejects a comma that is not thousands grouping in a comma file', async () => {
    const r = await checkCsvFile(csv('followers,ratio,verified\n"12,34",0.5,0\n"1,2345",0.5,0\n"0,5",0.5,0\n'), FEATURES)
    expect(r.rowCount).toBe(0)
    expect(r.rowErrors.map((e) => [e.row, e.field])).toEqual([[1, 'followers'], [2, 'followers'], [3, 'followers']])
    expect(r.ok).toBe(false)
  })

  it('rejects a second comma or a dot-and-comma mix in a semicolon file', async () => {
    const r = await checkCsvFile(csv('followers;ratio;verified\n1;0,5,5;0\n2;1.0,5;0\n3;0,5;0\n'), FEATURES)
    expect(r.rowErrors.map((e) => [e.row, e.field])).toEqual([[1, 'ratio'], [2, 'ratio']])
    expect(r.rowCount).toBe(1)
  })

  it('reports row-level errors with the spreadsheet row number, counting blank lines', async () => {
    const text = 'followers,ratio,verified\n1,0.5,0\n\n3,abc,0\n4,0.5\n5,0.5,0\n'
    const r = await checkCsvFile(csv(text), FEATURES)
    expect(r.rowCount).toBe(2)
    expect(r.rowErrors).toEqual([
      { row: 3, field: 'ratio', detail: "'ratio' must be a number (got 'abc')." },
      { row: 4, field: 'verified', detail: "'verified' must be a number (got '')." },
    ])
    expect(r.ok).toBe(true) // good rows are still uploaded, as on the server
  })

  it('rejects values Python would not parse as a finite number', async () => {
    const r = await checkCsvFile(csv('followers,ratio,verified\n0x10,1_0,0\nnan,inf,0\n1e999,1e-1,0\n'), FEATURES)
    expect(r.rowErrors.map((e) => [e.row, e.field])).toEqual([
      [1, 'followers'], [1, 'ratio'], [2, 'followers'], [2, 'ratio'], [3, 'followers'],
    ])
  })

  it('is not ok when no row is valid', async () => {
    const r = await checkCsvFile(csv('followers,ratio,verified\nx,y,z\n'), FEATURES)
    expect(r.ok).toBe(false)
    expect(r.rowCount).toBe(0)
  })

  it('previews the first five rows with account_ref', async () => {
    const rows = Array.from({ length: 8 }, (_, i) => `${i + 1},0.5,0,acct${i + 1}`).join('\n')
    const r = await checkCsvFile(csv(`followers,ratio,verified,account_ref\n${rows}\n`), FEATURES)
    expect(r.rowCount).toBe(8)
    expect(r.preview).toHaveLength(5)
    expect(r.preview[0]).toEqual({ followers: '1', ratio: '0.5', verified: '0', account_ref: 'acct1' })
  })

  it('caps the listed row errors at 100 but counts them all', async () => {
    const rows = Array.from({ length: 150 }, () => 'x,0.5,0').join('\n')
    const r = await checkCsvFile(csv(`followers,ratio,verified\n${rows}\n`), FEATURES)
    expect(r.rowErrors).toHaveLength(100)
    expect(r.rejectedTotal).toBe(150)
  })
})

describe('checkCsvFile: feature rules from the model description', () => {
  it('requires whole numbers for integer features', async () => {
    const r = await checkCsvFile(csv('followers,ratio,verified\n2.5,0.5,0\n"1,000",0.5,1\n3.0,0.5,0\n'), FEATURES, META)
    expect(r.rowErrors).toEqual([{ row: 1, field: 'followers', detail: "Feature 'followers' must be a whole number." }])
    expect(r.rowCount).toBe(2)
  })

  it('checks binary features and ranges like the server', async () => {
    const r = await checkCsvFile(csv('followers,ratio,verified\n-1,0.5,0\n1,1.5,0\n1,0.5,2\n'), FEATURES, META)
    expect(r.rowErrors.map((e) => e.detail)).toEqual([
      "Feature 'followers' must be at least 0.",
      "Feature 'ratio' must be at most 1.",
      "Feature 'verified' must be 0 or 1.",
    ])
  })
})
