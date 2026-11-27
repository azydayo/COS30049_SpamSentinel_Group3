// The review band in Plotly charts, drawn the way the CSS track draws it (components/ReviewBand.module.css): an opaque
// highlighter fill, diagonal hatching and a solid rule at each edge, all from the --band-* tokens, plus an ink needle
// for a score. Used by the spam score bar and the score histograms.
import type { ReviewBand } from '../../api/types'
import { hatchSegments } from '../../lib/band'
import { formatScore } from '../../lib/format'
import type { ChartTheme } from './plotly'

/**
 * Shapes for the band, under the data. `run` is how far each hatch line moves along the score axis over the full
 * height of the plot: about the plot's height divided by its width keeps the lines near 45 degrees.
 */
export function bandShapes(theme: ChartTheme, band: ReviewBand, run: number): Record<string, unknown>[] {
  const base = { xref: 'x', yref: 'paper', layer: 'below' }
  return [
    { ...base, type: 'rect', x0: band.low, x1: band.high, y0: 0, y1: 1, fillcolor: theme.bandFill, line: { width: 0 } },
    ...hatchSegments(band, run, theme.hatchStep).map((s) => ({ ...base, type: 'line', ...s, line: { color: theme.bandHatch, width: theme.line } })),
    ...[band.low, band.high].map((x) => ({ ...base, type: 'line', x0: x, x1: x, y0: 0, y1: 1, line: { color: theme.bandEdge, width: theme.lineStrong } })),
  ]
}

/** The ink needle at a score, above the data. */
export function needleShape(theme: ChartTheme, score: number): Record<string, unknown> {
  return { type: 'line', xref: 'x', yref: 'paper', x0: score, x1: score, y0: -0.04, y1: 1.04, line: { color: theme.text, width: theme.lineHeavy } }
}

/** The band's words, above the plot. */
export function bandAnnotation(theme: ChartTheme, band: ReviewBand): Record<string, unknown> {
  return {
    x: (band.low + band.high) / 2, y: 1, xref: 'x', yref: 'paper', yanchor: 'bottom', showarrow: false,
    text: `Review band ${formatScore(band.low)} to ${formatScore(band.high)}`,
    font: { size: theme.fontSize, color: theme.text, family: theme.displayFont },
    hovertext: `Review band ${formatScore(band.low)} to ${formatScore(band.high)}: scores here need a person to decide`,
  }
}
