// Dot plot of one score per data source, with two points per row: the source was in training (held-out accounts) and the
// source was left out (unseen). A measure switch picks macro-F1, TPR, TNR or ROC-AUC. Circle and diamond markers as well as
// two colours tell the points apart, so they still differ in greyscale. The same values are in a table below.
import { useState } from 'react'
import type { ModelScores } from '../../api/types'
import { Plot, axis, baseLayout, plotConfig, useChartTheme } from './plotly'
import styles from './SourceDotPlot.module.css'

export type Measure = 'f1_macro' | 'tpr' | 'tnr' | 'roc_auc'

export const MEASURES: { key: Measure; label: string; hint: string }[] = [
  { key: 'f1_macro', label: 'Macro-F1', hint: 'Average of the F1 score for spam and for genuine accounts; 1 is perfect.' },
  { key: 'tpr', label: 'TPR', hint: 'Share of spam accounts caught (true positive rate).' },
  { key: 'tnr', label: 'TNR', hint: 'Share of genuine accounts left alone (true negative rate).' },
  { key: 'roc_auc', label: 'ROC-AUC', hint: 'How well scores rank spam above genuine, whatever the cutoff; 0.5 is chance.' },
]

const SOURCE_NAME: Record<string, string> = { cresci: 'Cresci', fox8: 'fox8', honeypot: 'Honeypot' }
export const sourceName = (s: string) => SOURCE_NAME[s.toLowerCase()] ?? s

const fmt = (v: number | null) => (v === null ? 'n/a' : v.toFixed(3))

export function SourceDotPlot({ scores, measure: initial = 'f1_macro' }: { scores: ModelScores; measure?: Measure }) {
  const theme = useChartTheme()
  const [measure, setMeasure] = useState<Measure>(initial)
  const heldout = scores.heldout ?? {}
  const lodo = scores.lodo ?? {}
  const sources = Array.from(new Set([...Object.keys(heldout), ...Object.keys(lodo)]))
  if (sources.length === 0) return <p>No scores recorded for this model.</p>

  const pick = (group: typeof heldout) => sources.map((s) => group[s]?.[measure] ?? null)
  const seen = pick(heldout)
  const unseen = pick(lodo)
  const current = MEASURES.find((m) => m.key === measure)!
  const trace = (name: string, x: (number | null)[], colour: string, symbol: string) => ({
    type: 'scatter', mode: 'markers', name, x, y: sources,
    customdata: sources.map(sourceName),
    marker: { symbol, size: theme.marker, color: colour, line: { color: theme.text, width: theme.line } },
    hovertemplate: `%{customdata}: ${current.label} %{x:.3f}<br>${name}<extra></extra>`,
  })
  const data = [
    trace('Source seen in training', seen, theme.genuine, 'circle'),
    trace('Source left out', unseen, theme.spam, 'diamond'),
  ]
  const layout = {
    ...baseLayout(theme, `${current.label} for each data source`, 140 + sources.length * 70),
    xaxis: axis(theme, `${current.label} (0 to 1, higher is better)`, { range: [0, 1], dtick: 0.1 }),
    yaxis: axis(theme, '', { autorange: 'reversed', tickvals: sources, ticktext: sources.map(sourceName), type: 'category' }),
    legend: { orientation: 'h', y: -0.35, x: 0 },
  }

  return (
    <div>
      <fieldset className={styles.switch}>
        <legend>Measure</legend>
        {MEASURES.map((m) => (
          <label key={m.key} className={styles.option} title={m.hint}>
            <input type="radio" name="measure" value={m.key} checked={measure === m.key} onChange={() => setMeasure(m.key)} />
            {m.label}
          </label>
        ))}
      </fieldset>
      <p className={styles.hint}>{current.hint}</p>
      <Plot data={data} layout={layout} config={plotConfig} useResizeHandler style={{ width: '100%' }} />
      <details className={styles.details}>
        <summary>Scores per source (table)</summary>
        <table className={styles.table}>
          <caption className="visually-hidden">{current.label} for each data source, for sources seen in training and left out</caption>
          <thead><tr><th scope="col">Source</th><th scope="col">Seen in training</th><th scope="col">Left out</th></tr></thead>
          <tbody>
            {sources.map((s, i) => (
              <tr key={s}><th scope="row">{sourceName(s)}</th><td>{fmt(seen[i])}</td><td>{fmt(unseen[i])}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}
