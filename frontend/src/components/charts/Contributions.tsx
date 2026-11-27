// "Why this score": a diverging bar of each feature's push on the score, in log-odds. Right pushes toward spam, left toward genuine.
import type { Contribution } from '../../api/types'
import { featureLabel } from '../../lib/format'
import { Plot, axis, baseLayout, plotConfig, useChartTheme } from './plotly'

export const TOP = 10

/** Wraps a note onto lines of about 60 characters so the hover box stays readable. */
function wrap(text: string): string {
  return text.replace(/(.{1,60})(\s+|$)/g, '$1<br>').replace(/<br>$/, '')
}

export function Contributions({ items, showAll }: { items: Contribution[]; showAll: boolean }) {
  const theme = useChartTheme()
  // Items arrive largest first; keep that order from the top of the chart down.
  const shown = showAll ? items : items.slice(0, TOP)
  const labels = shown.map((c) => featureLabel(c.feature))
  const trace = (toward: 'spam' | 'genuine', colour: string, name: string) => {
    const rows = shown.filter((c) => c.toward === toward)
    return {
      type: 'bar', orientation: 'h', name, marker: { color: colour },
      x: rows.map((c) => c.contribution), y: rows.map((c) => featureLabel(c.feature)),
      customdata: rows.map((c) => [wrap(c.note), c.contribution.toFixed(2)]),
      hovertemplate: '%{y}: %{customdata[1]} log-odds toward ' + toward + '<br>%{customdata[0]}<extra></extra>',
    }
  }
  // The section heading already says "Why this score"; the chart title says how many reasons are shown.
  const title = shown.length < items.length ? `Top ${TOP} of ${items.length} reasons` : `All ${items.length} reasons`
  const layout = {
    ...baseLayout(theme, title, 150 + 26 * shown.length),
    barmode: 'relative',
    xaxis: axis(theme, 'Push on the score (log-odds): left toward genuine, right toward spam'),
    yaxis: { automargin: true, autorange: 'reversed', categoryorder: 'array', categoryarray: labels, gridcolor: theme.grid },
  }
  const data = [trace('spam', theme.spam, 'Toward spam'), trace('genuine', theme.genuine, 'Toward genuine')]
  return <Plot data={data} layout={layout} config={plotConfig} useResizeHandler style={{ width: '100%' }} />
}
