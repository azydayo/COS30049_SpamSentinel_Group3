// Tests for the small pure helpers behind Insights, Calibration and Help.
import { describe, expect, it } from 'vitest'
import { curvePointAt, percent, unseenScores } from './insights'

const curve = [
  { cutoff: 0.05, false_alarm_rate: 0.5, tpr: 0.99 },
  { cutoff: 0.5, false_alarm_rate: 0.1, tpr: 0.8 },
  { cutoff: 0.95, false_alarm_rate: 0.01, tpr: 0.3 },
]

describe('insights helpers', () => {
  it('formats a rate as a whole or one-decimal percent', () => {
    expect(percent(0.1)).toBe('10%')
    expect(percent(0.0833)).toBe('8.3%')
    expect(percent(1)).toBe('100%')
    expect(percent(0)).toBe('0%')
  })
  it('finds the curve point for a cutoff, or null', () => {
    expect(curvePointAt(curve, 0.5)?.tpr).toBe(0.8)
    expect(curvePointAt(curve, 0.51)).toBeNull()
  })
  it('lists unseen-source macro-F1 by source, in the order recorded', () => {
    const scores = { lodo: { cresci: { f1_macro: 0.775 }, honeypot: { f1_macro: 0.787 } } }
    expect(unseenScores(scores)).toEqual([{ source: 'cresci', f1: 0.775 }, { source: 'honeypot', f1: 0.787 }])
    expect(unseenScores({})).toEqual([])
  })
})
