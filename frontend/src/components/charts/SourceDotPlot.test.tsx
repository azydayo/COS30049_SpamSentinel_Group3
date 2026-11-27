// Tests for the per-source dot plot: two points per source, and the measure switch changes the plotted values and the table.
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

// Plotly needs a real canvas; the stand-in prints each trace's name, marker symbol and x values.
vi.mock('./plotly', () => ({
  useChartTheme: () => ({ spam: '#a', review: '#b', genuine: '#c', band: '#d', grid: '#e', axis: '#f', text: '#g', surface: '#h', font: 'x' }),
  baseLayout: () => ({}),
  axis: () => ({}),
  plotConfig: {},
  Plot: ({ data }: { data: { name: string; x: number[]; y: string[]; marker: { symbol: string } }[] }) => (
    <ul data-testid="plot">
      {data.map((t) => <li key={t.name}>{`${t.name}|${t.marker.symbol}|${t.y.join(',')}|${t.x.join(',')}`}</li>)}
    </ul>
  ),
}))

import { SourceDotPlot } from './SourceDotPlot'

afterEach(cleanup)

const scores = {
  heldout: { cresci: { f1_macro: 0.94, tpr: 0.9, tnr: 0.98, roc_auc: 0.99, accuracy: 0.94 }, fox8: { f1_macro: 0.93, tpr: 0.92, tnr: 0.94, roc_auc: 0.98, accuracy: 0.93 } },
  lodo: { cresci: { f1_macro: 0.775, tpr: 0.6, tnr: 0.95, roc_auc: 0.9, accuracy: 0.78 }, fox8: { f1_macro: 0.645, tpr: 0.4, tnr: 0.9, roc_auc: 0.8, accuracy: 0.65 } },
}
const rows = () => Array.from(screen.getByTestId('plot').querySelectorAll('li')).map((li) => li.textContent)

describe('SourceDotPlot', () => {
  it('plots held-out and unseen points per source, with different marker shapes', () => {
    render(<SourceDotPlot scores={scores} />)
    expect(rows()).toEqual([
      'Source seen in training|circle|cresci,fox8|0.94,0.93',
      'Source left out|diamond|cresci,fox8|0.775,0.645',
    ])
  })
  it('changes the plotted values when the measure changes', () => {
    render(<SourceDotPlot scores={scores} />)
    fireEvent.click(screen.getByRole('radio', { name: 'TPR' }))
    expect(rows()).toEqual([
      'Source seen in training|circle|cresci,fox8|0.9,0.92',
      'Source left out|diamond|cresci,fox8|0.6,0.4',
    ])
    fireEvent.click(screen.getByRole('radio', { name: 'ROC-AUC' }))
    expect(rows()[1]).toContain('0.9,0.8')
  })
  it('follows the measure prop for the starting measure', () => {
    render(<SourceDotPlot scores={scores} measure="tnr" />)
    expect(rows()[0]).toContain('0.98,0.94')
  })
  it('has a text equivalent table that follows the measure', () => {
    render(<SourceDotPlot scores={scores} />)
    expect(screen.getByRole('cell', { name: '0.775' })).toBeTruthy()
    fireEvent.click(screen.getByRole('radio', { name: 'TNR' }))
    expect(screen.getByRole('cell', { name: '0.900' })).toBeTruthy()
  })
  it('says so when there are no scores', () => {
    render(<SourceDotPlot scores={{}} />)
    expect(screen.getByText('No scores recorded for this model.')).toBeTruthy()
  })
})
