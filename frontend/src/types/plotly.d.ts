// Minimal type declarations: the partial Plotly bundle and react-plotly.js ship none, and the task allows no @types packages.
declare module 'plotly.js-cartesian-dist-min' {
  const Plotly: unknown
  export default Plotly
}

declare module 'react-plotly.js/factory' {
  import type { ComponentType, CSSProperties } from 'react'

  /** The props the app uses; data and layout stay loose because Plotly's own typings are not installed. */
  export interface PlotProps {
    data: Record<string, unknown>[]
    layout?: Record<string, unknown>
    config?: Record<string, unknown>
    style?: CSSProperties
    className?: string
    useResizeHandler?: boolean
    onClick?: (event: { points: { x?: unknown; y?: unknown; pointNumber: number; curveNumber: number }[] }) => void
  }
  export default function createPlotlyComponent(plotly: unknown): ComponentType<PlotProps>
}
