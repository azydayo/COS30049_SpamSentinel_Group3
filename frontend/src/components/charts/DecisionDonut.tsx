// Donut of how the accounts of one batch were decided (spam, genuine, escalate) against those not reviewed yet.
// Clicking a slice calls onSelect with its key. The section heading names the chart, so the chart has no title of its own. The same counts are in a table with "Show" buttons for keyboard use.
import { Plot, baseLayout, plotConfig, useChartTheme } from './plotly'
import styles from './DecisionDonut.module.css'

export type DecisionKey = 'spam' | 'genuine' | 'escalate' | 'unreviewed'
export type DecisionCounts = Record<DecisionKey, number>

const ORDER: DecisionKey[] = ['spam', 'genuine', 'escalate', 'unreviewed']
export const DECISION_SLICE_TEXT: Record<DecisionKey, string> = { spam: 'Spam', genuine: 'Genuine', escalate: 'Escalate', unreviewed: 'Not reviewed' }

export function DecisionDonut({ counts, onSelect }: { counts: DecisionCounts; onSelect: (key: DecisionKey) => void }) {
  const theme = useChartTheme()
  const keys = ORDER.filter((k) => counts[k] > 0)
  const total = keys.reduce((n, k) => n + counts[k], 0)
  if (total === 0) return <p>No accounts in this batch yet.</p>
  const colour: Record<DecisionKey, string> = { spam: theme.spam, genuine: theme.genuine, escalate: theme.review, unreviewed: theme.unreviewed }
  const data = [{
    type: 'pie', hole: 0.55, sort: false, direction: 'clockwise',
    labels: keys.map((k) => DECISION_SLICE_TEXT[k]), values: keys.map((k) => counts[k]),
    marker: { colors: keys.map((k) => colour[k]), line: { color: theme.surface, width: theme.lineStrong } },
    textinfo: 'value', textposition: 'outside', textfont: { color: theme.text },
    hovertemplate: '%{label}: %{value} (%{percent})<br>Click to show these accounts<extra></extra>',
  }]
  return (
    <div>
      <Plot data={data} layout={{ ...baseLayout(theme, '', 300), showlegend: true }} config={plotConfig} useResizeHandler style={{ width: '100%' }}
        onClick={(e: { points: { pointNumber?: number }[] }) => {
          const i = e.points[0]?.pointNumber
          if (typeof i === 'number' && keys[i]) onSelect(keys[i])
        }} />
      <details className={styles.details}>
        <summary>Decision counts (table)</summary>
        <table className={styles.table}>
          <caption className="visually-hidden">Number of accounts by decision in the latest batch</caption>
          <thead><tr><th scope="col">Decision</th><th scope="col">Accounts</th><th scope="col">Filter</th></tr></thead>
          <tbody>
            {keys.map((k) => (
              <tr key={k}>
                <th scope="row">{DECISION_SLICE_TEXT[k]}</th>
                <td>{counts[k].toLocaleString('en')}</td>
                <td><button type="button" className="secondary" onClick={() => onSelect(k)}
                  aria-label={`Show the ${counts[k]} accounts ${k === 'unreviewed' ? 'not reviewed' : `marked ${DECISION_SLICE_TEXT[k].toLowerCase()}`}`}>Show</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}
