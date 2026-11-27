// The one Plotly setup every chart uses. Bundle: plotly.js-cartesian-dist-min, the smallest official partial bundle that has
// bar, box, histogram, pie and scatter together (plotly.js-basic lacks box and histogram). Colours come from the design tokens.
import Plotly from 'plotly.js-cartesian-dist-min'
import createPlotlyComponent from 'react-plotly.js/factory'
import { useEffect, useState } from 'react'

export const Plot = createPlotlyComponent(Plotly)

/** Chart colours, fonts and sizes, read from the CSS custom properties at render time. */
export interface ChartTheme {
  spam: string
  review: string
  genuine: string
  unreviewed: string
  bandFill: string
  bandHatch: string
  bandEdge: string
  grid: string
  axis: string
  text: string
  surface: string
  font: string
  displayFont: string
  /** Font sizes in px. */
  fontSize: number
  fontSizeSmall: number
  titleSize: number
  /** Line widths in px. */
  lineThin: number
  line: number
  lineStrong: number
  lineHeavy: number
  /** Marker sizes in px. */
  marker: number
  markerSmall: number
  /** Plot margins in px. */
  margin: number
  marginTop: number
  marginTopBare: number
  /** Spacing of the band's hatch lines, in score units. */
  hatchStep: number
}

type TextKey = { [K in keyof ChartTheme]: ChartTheme[K] extends string ? K : never }[keyof ChartTheme]
type NumberKey = Exclude<keyof ChartTheme, TextKey>

// Each theme entry's token, and the neutral value used if the token is missing. A missing token is a bug in tokens.css,
// so it is reported in the console (once per token) instead of being hidden behind a made-up colour or size.
const TEXT_TOKENS: Record<TextKey, [string, string]> = {
  spam: ['--chart-spam', 'gray'],
  review: ['--chart-review', 'gray'],
  genuine: ['--chart-genuine', 'gray'],
  unreviewed: ['--chart-unreviewed', 'gray'],
  bandFill: ['--band-fill', 'silver'],
  bandHatch: ['--band-hatch', 'gray'],
  bandEdge: ['--band-edge', 'gray'],
  grid: ['--chart-grid', 'silver'],
  axis: ['--chart-axis', 'gray'],
  text: ['--color-text', 'black'],
  surface: ['--color-surface', 'white'],
  font: ['--font-body', 'sans-serif'],
  displayFont: ['--font-display', 'sans-serif'],
}
const NUMBER_TOKENS: Record<NumberKey, [string, number]> = {
  fontSize: ['--chart-font-size', 12],
  fontSizeSmall: ['--chart-font-size-sm', 12],
  titleSize: ['--chart-title-size', 12],
  lineThin: ['--chart-line-thin', 1],
  line: ['--chart-line', 1],
  lineStrong: ['--chart-line-strong', 1],
  lineHeavy: ['--chart-line-heavy', 1],
  marker: ['--chart-marker', 6],
  markerSmall: ['--chart-marker-sm', 6],
  margin: ['--chart-margin', 0],
  marginTop: ['--chart-margin-top', 0],
  marginTopBare: ['--chart-margin-top-bare', 0],
  hatchStep: ['--chart-hatch-step', 0.02],
}

const reported = new Set<string>()
function missing(name: string, neutral: string | number) {
  if (reported.has(name)) return
  reported.add(name)
  console.error(`Design token ${name} is not set in tokens.css; the chart uses ${neutral} instead.`)
}

export function readTheme(): ChartTheme {
  const style = getComputedStyle(document.documentElement)
  const theme = {} as Record<keyof ChartTheme, string | number>
  for (const [key, [name, neutral]] of Object.entries(TEXT_TOKENS)) {
    const value = style.getPropertyValue(name).trim()
    if (!value) missing(name, neutral)
    theme[key as TextKey] = value || neutral
  }
  for (const [key, [name, neutral]] of Object.entries(NUMBER_TOKENS)) {
    const value = Number.parseFloat(style.getPropertyValue(name))
    if (!Number.isFinite(value)) missing(name, neutral)
    theme[key as NumberKey] = Number.isFinite(value) ? value : neutral
  }
  return theme as unknown as ChartTheme
}

/** The theme, read again whenever the operating system switches between light and dark. */
export function useChartTheme(): ChartTheme {
  const [theme, setTheme] = useState(readTheme)
  useEffect(() => {
    const query = window.matchMedia('(prefers-color-scheme: dark)')
    // Wait a tick so the stylesheet's own media query has applied before the tokens are read.
    const update = () => window.setTimeout(() => setTheme(readTheme()), 0)
    query.addEventListener('change', update)
    return () => query.removeEventListener('change', update)
  }, [])
  return theme
}

/** Layout settings shared by all charts: transparent background, token fonts and colours, title on the left. An empty
 * title leaves it out, for a chart whose section heading already says what it shows. */
export function baseLayout(theme: ChartTheme, title: string, height: number): Record<string, unknown> {
  return {
    title: { text: title, x: 0, xanchor: 'left', font: { family: theme.displayFont, size: theme.titleSize, color: theme.text } },
    height,
    paper_bgcolor: 'rgba(0,0,0,0)',
    plot_bgcolor: 'rgba(0,0,0,0)',
    font: { family: theme.font, color: theme.axis, size: theme.fontSize },
    hoverlabel: { bgcolor: theme.surface, bordercolor: theme.text, font: { color: theme.text, family: theme.font } },
    legend: { orientation: 'h', y: -0.3, x: 0 },
    margin: { l: theme.margin, r: theme.margin, t: title ? theme.marginTop : theme.marginTopBare, b: theme.margin },
  }
}

/** Axis settings with token grid and line colours. */
export function axis(theme: ChartTheme, title: string, extra: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    title: { text: title, standoff: 8 },
    gridcolor: theme.grid,
    linecolor: theme.axis,
    zerolinecolor: theme.axis,
    automargin: true,
    ...extra,
  }
}

export const plotConfig = { displayModeBar: false, responsive: true }
