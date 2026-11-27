// "Account vs typical": box plots of the genuine and spam ranges for one feature, with this account's value marked.
import type { FeatureMeta } from '../../api/types'
import { formatValue } from '../../lib/format'
import { Plot, axis, baseLayout, plotConfig, useChartTheme } from './plotly'

/** Reference spread for one class: the bundle's p10, q1, median, q3 and p90. */
export interface ClassSpread {
  p10: number
  q1: number
  median: number
  q3: number
  p90: number
}

const FIELDS = ['p10', 'q1', 'median', 'q3', 'p90'] as const
/** True when a class's spread has all five finite numbers. */
function complete(s: Partial<ClassSpread> | undefined): s is ClassSpread {
  return !!s && FIELDS.every((k) => typeof s[k] === 'number' && Number.isFinite(s[k]))
}

export function FeatureVsTypical({ feature, value, reference }: {
  feature: FeatureMeta
  value: number | null
  reference: { spam?: Partial<ClassSpread>; genuine?: Partial<ClassSpread> } | undefined
}) {
  const theme = useChartTheme()
  if (!reference || !complete(reference.spam) || !complete(reference.genuine)) {
    return <p>No reference data for this feature.</p>
  }
  const rows: [string, ClassSpread, string][] = [
    ['Genuine accounts', reference.genuine, theme.genuine],
    ['Spam accounts', reference.spam, theme.spam],
  ]
  const unit = feature.unit ? ` (${feature.unit})` : ''
  const box = ([name, s, colour]: [string, ClassSpread, string]) => ({
    type: 'box', orientation: 'h', name, y: [name], q1: [s.q1], median: [s.median], q3: [s.q3],
    lowerfence: [s.p10], upperfence: [s.p90], marker: { color: colour }, line: { color: colour },
    fillcolor: 'rgba(0,0,0,0)', showlegend: false,
    hovertemplate: `${name}<br>middle half ${formatValue(s.q1)} to ${formatValue(s.q3)}<br>median ${formatValue(s.median)}<br>` +
      `whiskers ${formatValue(s.p10)} (10th percentile) to ${formatValue(s.p90)} (90th)<extra></extra>`,
  })
  const data: Record<string, unknown>[] = rows.map(box)
  if (value !== null) {
    data.push({
      type: 'scatter', mode: 'markers', name: 'This account', x: [value, value], y: rows.map((r) => r[0]),
      marker: { symbol: 'diamond', size: theme.markerSmall, color: theme.text, line: { color: theme.surface, width: theme.line } },
      hovertemplate: `This account: ${formatValue(value)}${feature.unit ? ' ' + feature.unit : ''}<extra></extra>`,
    })
  }
  const layout = {
    ...baseLayout(theme, 'Account vs typical', 280),
    showlegend: value !== null,
    xaxis: axis(theme, `${feature.description}${unit}`),
    yaxis: { automargin: true, gridcolor: theme.grid },
  }
  return <Plot data={data} layout={layout} config={plotConfig} useResizeHandler style={{ width: '100%' }} />
}
