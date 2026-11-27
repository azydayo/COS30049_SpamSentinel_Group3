// Tests for the histogram's range helpers: a bar's filter uses the server's edges (exclusive high except the last bar).
import { describe, expect, it } from 'vitest'
import type { HistogramBin } from '../../api/types'
import { binOfRange, binTotal, rangeOfBin } from './ScoreHistogram'

const bins: HistogramBin[] = Array.from({ length: 4 }, (_, i) => ({
  low: i / 4, high: (i + 1) / 4, likely_spam: i, needs_review: 1, likely_genuine: 2,
}))

describe('histogram ranges', () => {
  it('uses the exact server edges, exclusive except for the last bar', () => {
    expect(rangeOfBin(bins, 1)).toEqual({ min: 0.25, max: 0.5, exclusive: true })
    expect(rangeOfBin(bins, 3)).toEqual({ min: 0.75, max: 1, exclusive: false })
  })
  it('finds the bar a range came from, or -1', () => {
    expect(binOfRange(bins, rangeOfBin(bins, 2))).toBe(2)
    expect(binOfRange(bins, { min: 0.25, max: 0.5, exclusive: false })).toBe(-1)
    expect(binOfRange(bins, null)).toBe(-1)
  })
  it('totals a bar across labels', () => {
    expect(binTotal(bins[3])).toBe(6)
  })
})
