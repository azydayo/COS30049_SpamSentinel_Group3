// Tests for the review band geometry shared by the CSS track and the charts.
import { describe, expect, it } from 'vitest'
import { bandBox, hatchSegments, trackPercent } from './band'

describe('band geometry', () => {
  it('places the band and a score on a 0 to 1 track, clamped', () => {
    expect(bandBox({ low: 0.35, high: 0.65 })).toEqual({ left: '35%', width: '30%' })
    expect(trackPercent(1.4)).toBe('100%')
    expect(trackPercent(-0.2)).toBe('0%')
  })
  it('keeps every hatch line inside the band and climbing to the right', () => {
    const band = { low: 0.35, high: 0.65 }
    const lines = hatchSegments(band, 0.2, 0.02)
    expect(lines.length).toBeGreaterThan(10)
    for (const l of lines) {
      expect(l.x0).toBeGreaterThanOrEqual(band.low - 1e-9)
      expect(l.x1).toBeLessThanOrEqual(band.high + 1e-9)
      expect(l.y0).toBeGreaterThanOrEqual(0)
      expect(l.y1).toBeLessThanOrEqual(1)
      expect(l.x1).toBeGreaterThan(l.x0)
      expect(l.y1).toBeGreaterThan(l.y0)
    }
  })
  it('draws nothing for an empty band', () => {
    expect(hatchSegments({ low: 0.5, high: 0.5 }, 0.2, 0.02)).toEqual([])
  })
})
