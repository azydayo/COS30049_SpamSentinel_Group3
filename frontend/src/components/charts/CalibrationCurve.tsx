// Line chart for calibration: false-alarm rate and share of spam caught (TPR) against the cutoff, with the 10% target and the
// suggested cutoff marked. The lines differ in dash as well as colour. A table lists the same numbers every 0.05.
import type { CalibrationResult } from '../../api/types'
import { curvePointAt, percent } from '../../lib/insights'
import { Plot, axis, baseLayout, plotConfig, useChartTheme } from './plotly'
import styles from './SourceDotPlot.module.css'

export function CalibrationCurve({ curve, suggested }: { curve: CalibrationResult['curve']; suggested: number }) {
  const theme = useChartTheme()
  const x = curve.map((p) => p.cutoff)
  const line = (name: string, y: number[], colour: string, dash: string) => ({
    type: 'scatter', mode: 'lines', name, x, y, line: { color: colour, width: theme.lineHeavy, dash },
    hovertemplate: `Cutoff %{x:.2f}: ${name.toLowerCase()} %{y:.1%}<extra></extra>`,
  })
  const data = [
    line('False-alarm rate', curve.map((p) => p.false_alarm_rate), theme.spam, 'solid'),
    line('Spam caught (TPR)', curve.map((p) => p.tpr), theme.genuine, 'dash'),
  ]
  const layout = {
    ...baseLayout(theme, 'False alarms and spam caught at each cutoff', 340),
    xaxis: axis(theme, 'Cutoff (score at or above it is flagged)', { range: [0.05, 0.95], dtick: 0.1 }),
    yaxis: axis(theme, 'Share of accounts', { range: [0, 1.02], tickformat: '.0%', dtick: 0.2 }),
    legend: { orientation: 'h', y: -0.4, x: 0 },
    shapes: [
      { type: 'line', xref: 'paper', x0: 0, x1: 1, yref: 'y', y0: 0.1, y1: 0.1, line: { color: theme.axis, width: theme.lineThin, dash: 'dot' } },
      { type: 'line', xref: 'x', x0: suggested, x1: suggested, yref: 'paper', y0: 0, y1: 1, line: { color: theme.text, width: theme.lineStrong } },
    ],
    annotations: [
      { x: 1, xref: 'paper', y: 0.1, yref: 'y', xanchor: 'right', yanchor: 'bottom', showarrow: false, text: '10% false-alarm target', font: { size: theme.fontSizeSmall, color: theme.axis } },
      { x: suggested, xref: 'x', y: 1, yref: 'paper', xanchor: 'left', yanchor: 'bottom', showarrow: false, text: `Suggested ${suggested.toFixed(2)}`, font: { size: theme.fontSizeSmall, color: theme.text } },
    ],
  }
  // Every 0.05, plus the suggested cutoff's own point (found with a tolerance: the cutoffs are floats).
  const chosen = curvePointAt(curve, suggested)
  const rows = curve.filter((p) => Math.abs(p.cutoff * 20 - Math.round(p.cutoff * 20)) < 1e-6 || p === chosen)
  return (
    <div>
      <Plot data={data} layout={layout} config={plotConfig} useResizeHandler style={{ width: '100%' }} />
      <details className={styles.details}>
        <summary>Curve values (table)</summary>
        <table className={styles.table}>
          <caption className="visually-hidden">False-alarm rate and share of spam caught for each cutoff</caption>
          <thead><tr><th scope="col">Cutoff</th><th scope="col">False-alarm rate</th><th scope="col">Spam caught</th></tr></thead>
          <tbody>
            {rows.map((p) => (
              <tr key={p.cutoff}><th scope="row">{p.cutoff.toFixed(2)}{p === chosen ? ' (suggested)' : ''}</th><td>{percent(p.false_alarm_rate)}</td><td>{percent(p.tpr)}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}
