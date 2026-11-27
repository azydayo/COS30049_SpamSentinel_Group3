// Tests for the chart theme: values come from the design tokens; a missing token falls back to a neutral value and is
// reported once (not on every chart render), so test runs and the console stay quiet.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { readTheme } from './plotly'

afterEach(() => {
  document.documentElement.removeAttribute('style')
  vi.restoreAllMocks()
})

describe('readTheme', () => {
  it('reads colours and sizes from the tokens', () => {
    const root = document.documentElement.style
    root.setProperty('--chart-spam', '#c0462c')
    root.setProperty('--chart-font-size', '12')
    root.setProperty('--chart-hatch-step', '0.016')
    const quiet = vi.spyOn(console, 'error').mockImplementation(() => {})
    const theme = readTheme()
    expect(theme.spam).toBe('#c0462c')
    expect(theme.fontSize).toBe(12)
    expect(theme.hatchStep).toBe(0.016)
    expect(quiet).not.toHaveBeenCalledWith(expect.stringContaining('--chart-spam '))
  })

  it('uses neutral values for missing tokens and reports each one only once', () => {
    const errors = vi.spyOn(console, 'error').mockImplementation(() => {})
    const theme = readTheme()
    expect(theme.genuine).toBe('gray')
    expect(theme.lineHeavy).toBe(1)
    const first = errors.mock.calls.length
    expect(first).toBeGreaterThan(0)
    readTheme()
    readTheme()
    expect(errors.mock.calls.length).toBe(first)
  })
})
