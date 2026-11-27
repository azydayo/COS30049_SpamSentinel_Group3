// Histogram of spam scores from GET /batches/{id}/histogram: one stacked bar per score range (genuine, review, spam by
// the server's labels), review band drawn as on every score (charts/band.ts). Clicking a bar chooses that range (onSelectRange) using the server's own
// edges, so the bar's count equals the filtered total. The same counts are in a table with "Show" buttons for keyboard use.
import type { HistogramBin, LabelCounts, ReviewBand } from '../../api/types'
import { formatScore } from '../../lib/format'
import { bandAnnotation, bandShapes } from './band'
import { Plot, axis, baseLayout, plotConfig, useChartTheme } from './plotly'
import styles from './ScoreHistogram.module.css'

/** A bar's range as filter values: min is inclusive; max is exclusive except for the last bar (which includes 1.0). */
export interface ScoreRange {
  min: number
  max: number
  exclusive: boolean
}

export const rangeOfBin = (bins: HistogramBin[], i: number): ScoreRange => ({ min: bins[i].low, max: bins[i].high, exclusive: i < bins.length - 1 })

/** Number of accounts in a bar. */
export const binTotal = (b: LabelCounts) => b.likely_spam + b.needs_review + b.likely_genuine

/** The bar a filter range came from, or -1 when it is not exactly one bar. */
export function binOfRange(bins: HistogramBin[], range: ScoreRange | null | undefined): number {
  if (!range) return -1
  return bins.findIndex((_, i) => {
    const r = rangeOfBin(bins, i)
    return r.min === range.min && r.max === range.max && r.exclusive === range.exclusive
  })
}

const rangeText = (b: HistogramBin) => `${formatScore(b.low)} to ${formatScore(b.high)}`

interface Props {
  bins: HistogramBin[]
  band: ReviewBand
  onSelectRange: (range: ScoreRange) => void
  /** The range currently used as a filter; its bar is drawn solid and the others lighter. */
  selected?: ScoreRange | null
  /** Chart title; empty when the section heading already names the chart. */
  title?: string
}

export function ScoreHistogram({ bins, band, onSelectRange, selected, title = 'Spam scores in this batch' }: Props) {
  const theme = useChartTheme()
  const chosen = binOfRange(bins, selected)
  const opacity = bins.map((_, i) => (chosen === -1 || chosen === i ? 1 : 0.4))
  const trace = (key: keyof LabelCounts, name: string, colour: string) => ({
    type: 'bar', name, x: bins.map((b) => (b.low + b.high) / 2), y: bins.map((b) => b[key]),
    width: bins.map((b) => (b.high - b.low) * 0.92),
    customdata: bins.map((b) => rangeText(b)),
    marker: { color: colour, opacity },
    hovertemplate: `Scores %{customdata}: %{y} ${name.toLowerCase()}<br>Click to show these accounts<extra></extra>`,
  })
  const data = [
    trace('likely_genuine', 'Likely genuine', theme.genuine),
    trace('needs_review', 'Needs review', theme.review),
    trace('likely_spam', 'Likely spam', theme.spam),
  ]
  const layout = {
    ...baseLayout(theme, title, 300),
    barmode: 'stack',
    bargap: 0,
    xaxis: axis(theme, 'Spam score (0 = genuine, 1 = spam)', { range: [0, 1], tick0: 0, dtick: 0.1 }),
    yaxis: axis(theme, 'Number of accounts', { rangemode: 'tozero' }),
    shapes: bandShapes(theme, band, 0.3),
    annotations: [bandAnnotation(theme, band)],
  }

  return (
    <div>
      <Plot data={data} layout={layout} config={plotConfig} useResizeHandler style={{ width: '100%' }}
        onClick={(e) => {
          const i = e.points[0]?.pointNumber
          if (typeof i === 'number' && bins[i]) onSelectRange(rangeOfBin(bins, i))
        }} />
      <details className={styles.details}>
        <summary>Counts per score range (table)</summary>
        <div className={styles.scroll} tabIndex={0} role="region" aria-label="Counts per score range">
        <table className={styles.table}>
          <caption className="visually-hidden">Number of accounts in each score range, by label</caption>
          <thead>
            <tr><th scope="col">Score range</th><th scope="col">Likely genuine</th><th scope="col">Needs review</th><th scope="col">Likely spam</th><th scope="col">Total</th><th scope="col">Filter</th></tr>
          </thead>
          <tbody>
            {bins.map((b, i) => (
              <tr key={i}>
                <th scope="row">{rangeText(b)}</th>
                <td>{b.likely_genuine.toLocaleString('en')}</td>
                <td>{b.needs_review.toLocaleString('en')}</td>
                <td>{b.likely_spam.toLocaleString('en')}</td>
                <td>{binTotal(b).toLocaleString('en')}</td>
                <td><button type="button" className="secondary" onClick={() => onSelectRange(rangeOfBin(bins, i))} disabled={binTotal(b) === 0}
                  aria-label={`Show the ${binTotal(b)} accounts scoring ${rangeText(b)}`}>Show</button></td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      </details>
    </div>
  )
}
