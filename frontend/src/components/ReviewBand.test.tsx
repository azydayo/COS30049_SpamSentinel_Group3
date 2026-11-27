// ScoreCell and formatScore tolerate a missing score (a row not yet scored) instead of throwing; formatDay keeps the day.
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { formatDay, formatScore } from '../lib/format'
import { ScoreCell } from './ReviewBand'

afterEach(cleanup)

describe('missing scores', () => {
  it('formatScore reads "not scored" for null or undefined', () => {
    expect(formatScore(null)).toBe('not scored')
    expect(formatScore(undefined)).toBe('not scored')
    expect(formatScore(0.987)).toBe('0.99')
  })
  it('ScoreCell renders a null score without a needle', () => {
    const { container } = render(<ScoreCell score={null} band={{ low: 0.35, high: 0.65 }} />)
    expect(screen.getByText('not scored')).toBeTruthy()
    expect(container.querySelectorAll('span').length).toBe(2)
  })
})

describe('formatDay', () => {
  it('prints the calendar date as written, whatever the timezone', () => {
    expect(formatDay('2026-10-31')).toBe('Oct 31, 2026')
    expect(formatDay('2026-11-01T00:30:00-08:00')).toBe('Nov 1, 2026')
    expect(formatDay('soon')).toBe('soon')
  })
})
