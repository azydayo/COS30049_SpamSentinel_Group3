// Geometry of the review band, shared by the CSS track (ReviewBand, ScoreCell) and the Plotly charts (charts/band.ts),
// so the band sits in the same place and is hatched the same way wherever a score appears.
import type { ReviewBand } from '../api/types'

const clamp = (x: number) => Math.min(Math.max(x, 0), 1)
const pct = (x: number) => `${Number((x * 100).toFixed(3))}%`

/** A score from 0 to 1 as a CSS percentage along the track. */
export const trackPercent = (x: number) => pct(clamp(x))

/** Left edge and width of the band on a 0 to 1 track, as CSS percentages. */
export function bandBox(band: ReviewBand): { left: string; width: string } {
  const low = clamp(band.low)
  return { left: pct(low), width: pct(Math.max(clamp(band.high) - low, 0)) }
}

export interface Segment {
  x0: number
  y0: number
  x1: number
  y1: number
}

/**
 * Hatch lines for the band in chart coordinates: x is the score, y runs 0 to 1 up the plot. Each line climbs from
 * bottom left to top right (like the CSS hatching), moving `run` along x over the full height, one every `step`,
 * and is cut to the band's edges.
 */
export function hatchSegments(band: ReviewBand, run: number, step: number): Segment[] {
  const { low, high } = band
  if (!(high > low) || run <= 0 || step <= 0) return []
  const out: Segment[] = []
  for (let s = low - run + step / 2; s < high; s += step) {
    // The line is x = s + run * y; keep the part with low <= x <= high and 0 <= y <= 1.
    const t0 = Math.max(0, (low - s) / run)
    const t1 = Math.min(1, (high - s) / run)
    if (t1 <= t0) continue
    out.push({ x0: s + run * t0, y0: t0, x1: s + run * t1, y1: t1 })
  }
  return out
}
