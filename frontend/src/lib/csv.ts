// Browser-side check of a batch CSV before upload. It applies the same rules as the server's parse_csv
// (backend/app/services/batches.py): 4 MB, UTF-8 with or without BOM, ";" or "," delimiter, decimal commas, thousands
// grouping, whole numbers, and one error per bad cell, so the preview never disagrees with the upload.
import Papa from 'papaparse'
import type { FeatureMeta, RowError } from '../api/types'

export const MAX_CSV_BYTES = 4 * 1024 * 1024
export const MAX_ROW_ERRORS = 100
const PREVIEW_ROWS = 5
const GROUPED = /^-?\d{1,3}(,\d{3})+(\.\d+)?$/ // thousands grouping, e.g. 1,234.5
const PLAIN_NUMBER = /^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$/ // what Python's float() reads, minus inf and nan

export interface CsvCheck {
  /** True when the file can be uploaded: no file-level problem, no missing column, at least one valid row. */
  ok: boolean
  /** Rows without any error. Rows with errors are skipped by the server, the rest are scored. */
  rowCount: number
  missingColumns: string[]
  /** One entry per bad cell, at most MAX_ROW_ERRORS; the full count is rejectedTotal. */
  rowErrors: RowError[]
  rejectedTotal: number
  /** The first five data rows as typed, keyed by column name. */
  preview: Record<string, string>[]
  /** Column names found in the header row. */
  columns: string[]
  /** A problem with the whole file (type, size, encoding, no header); null when there is none. */
  fileError: string | null
}

const empty = (fileError: string | null): CsvCheck => ({
  ok: false, rowCount: 0, missingColumns: [], rowErrors: [], rejectedTotal: 0, preview: [], columns: [], fileError,
})

/** One cell as a number: a comma is a decimal point in ";" files and thousands grouping in "," files. Null when invalid. */
function toNumber(cell: string, delimiter: string): number | null {
  let s = cell.trim()
  if (s.includes(',')) {
    const commas = s.split(',').length - 1
    if (delimiter === ';' && commas === 1 && !s.includes('.')) s = s.replace(',', '.')
    else if (delimiter === ',' && GROUPED.test(s)) s = s.replace(/,/g, '')
    else return null
  }
  if (!s || s.includes('_') || !PLAIN_NUMBER.test(s)) return null
  const v = Number(s)
  return Number.isFinite(v) ? v : null
}

/** The server's range and kind rules for one number (check_feature_value, then the whole-number rule); a message or null. */
function featureProblem(m: FeatureMeta, v: number): string | null {
  const { min, max } = m.valid_range
  if (m.binary && v !== 0 && v !== 1) return `Feature '${m.name}' must be 0 or 1.`
  if (min !== null && v < min) return `Feature '${m.name}' must be at least ${min}.`
  if (max !== null && v > max) return `Feature '${m.name}' must be at most ${max}.`
  if (m.integer && !Number.isInteger(v)) return `Feature '${m.name}' must be a whole number.`
  return null
}

/**
 * Check a CSV file against the model's feature columns. `meta` (from GET /model) adds the range, binary and
 * whole-number rules; without it only the number format is checked.
 */
export async function checkCsvFile(file: File, features: string[], meta: FeatureMeta[] = []): Promise<CsvCheck> {
  if (!/\.csv$/i.test(file.name)) return empty('Choose a .csv file.')
  if (file.size > MAX_CSV_BYTES) return empty('The file is larger than 4 MB.')
  let text: string
  try {
    // fatal: true rejects bad UTF-8; the decoder drops a leading BOM by itself.
    text = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer())
  } catch {
    return empty('The file is not UTF-8 text. Save it as CSV (UTF-8) and try again.')
  }
  const firstLine = text.split('\n', 1)[0]
  const count = (ch: string) => firstLine.split(ch).length - 1
  const delimiter = count(';') > count(',') ? ';' : ','
  const records = Papa.parse<string[]>(text, { delimiter, header: false, skipEmptyLines: false }).data
  if (records.length === 0 || !records[0].some((c) => c.trim())) return empty('The file has no header row.')

  const header = records[0].map((c) => c.trim())
  const missingColumns = features.filter((f) => !header.includes(f))
  const base = { ...empty(null), columns: header, missingColumns }
  if (missingColumns.length > 0) return base

  const position = new Map(features.map((f) => [f, header.indexOf(f)]))
  const byName = new Map(meta.map((m) => [m.name, m]))
  const rowErrors: RowError[] = []
  let rejectedTotal = 0
  let rowCount = 0
  const preview: Record<string, string>[] = []

  records.slice(1).forEach((rec, i) => {
    if (!rec.some((c) => c.trim())) return // blank lines are skipped but still counted in the row number
    const row = i + 1
    let bad = false
    for (const f of features) {
      const cell = rec[position.get(f)!] ?? ''
      const v = toNumber(cell, delimiter)
      const m = byName.get(f)
      const detail = v === null ? `'${f}' must be a number (got '${cell.trim().slice(0, 50)}').` : m ? featureProblem(m, v) : null
      if (detail === null) continue
      bad = true
      rejectedTotal += 1
      if (rowErrors.length < MAX_ROW_ERRORS) rowErrors.push({ row, field: f, detail })
    }
    if (!bad) rowCount += 1
    if (preview.length < PREVIEW_ROWS) preview.push(Object.fromEntries(header.map((h, k) => [h, (rec[k] ?? '').trim()])))
  })
  return { ...base, ok: rowCount > 0, rowCount, rowErrors, rejectedTotal, preview }
}
