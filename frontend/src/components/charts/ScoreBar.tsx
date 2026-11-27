// Spam score as a bullet bar from 0 to 1, with the review band drawn behind it (charts/band.ts, the same treatment as the
// CSS track), an ink needle at the score, and hover text for the exact score.
import type { Label, ReviewBand } from '../../api/types'
import { formatScore, LABEL_TEXT } from '../../lib/format'
import { bandAnnotation, bandShapes, needleShape } from './band'
import { Plot, axis, baseLayout, plotConfig, useChartTheme } from './plotly'

export function ScoreBar({ score, band, label }: { score: number; band: ReviewBand; label: Label }) {
  const theme = useChartTheme()
  // Colour follows the server's label (never recomputed here); the words come with it in the hover text.
  const colour = label === 'likely_spam' ? theme.spam : label === 'likely_genuine' ? theme.genuine : theme.review
  const zone = LABEL_TEXT[label].toLowerCase()
  const layout = {
    ...baseLayout(theme, 'Spam score', 190),
    showlegend: false,
    xaxis: axis(theme, 'Spam score (0 = genuine, 1 = spam)', { range: [0, 1], tick0: 0, dtick: 0.1 }),
    yaxis: { visible: false, range: [-0.5, 0.5], fixedrange: true },
    // The band below the bar, so the score stays readable; the needle on top.
    shapes: [...bandShapes(theme, band, 0.12), needleShape(theme, score)],
    annotations: [bandAnnotation(theme, band)],
  }
  const data = [
    { type: 'bar', orientation: 'h', x: [score], y: [''], width: 0.4, marker: { color: colour },
      name: 'Spam score', hovertemplate: `Spam score ${formatScore(score)} (${zone})<extra></extra>` },
  ]
  return <Plot data={data} layout={layout} config={plotConfig} useResizeHandler style={{ width: '100%' }} />
}
