// Tests for the decisions donut: one slice per non-zero count, and a click (on a slice or its table button) reports the key.
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

// Plotly needs a real canvas; the stand-in shows the slices it was given and lets a test click one.
vi.mock('./plotly', () => ({
  useChartTheme: () => ({ spam: '#a', review: '#b', genuine: '#c', band: '#d', grid: '#e', axis: '#f', text: '#g', surface: '#h', font: 'x' }),
  baseLayout: () => ({}),
  plotConfig: {},
  Plot: ({ data, onClick }: { data: { labels: string[]; values: number[] }[]; onClick: (e: unknown) => void }) => (
    <ul data-testid="plot">
      {data[0].labels.map((l, i) => <li key={l}><button onClick={() => onClick({ points: [{ pointNumber: i }] })}>{`${l}:${data[0].values[i]}`}</button></li>)}
    </ul>
  ),
}))

import { DecisionDonut } from './DecisionDonut'

afterEach(cleanup)

const counts = { spam: 3, genuine: 0, escalate: 2, unreviewed: 5 }

describe('DecisionDonut', () => {
  it('draws one slice per non-zero count', () => {
    render(<DecisionDonut counts={counts} onSelect={() => {}} />)
    const slices = screen.getAllByTestId('plot')[0].querySelectorAll('li')
    expect(Array.from(slices).map((s) => s.textContent)).toEqual(['Spam:3', 'Escalate:2', 'Not reviewed:5'])
  })
  it('calls onSelect with the key when a slice is clicked', () => {
    const onSelect = vi.fn()
    render(<DecisionDonut counts={counts} onSelect={onSelect} />)
    fireEvent.click(screen.getByText('Escalate:2'))
    expect(onSelect).toHaveBeenCalledWith('escalate')
  })
  it('has a text equivalent with a Show button per non-zero count', () => {
    const onSelect = vi.fn()
    render(<DecisionDonut counts={counts} onSelect={onSelect} />)
    fireEvent.click(screen.getByRole('button', { name: 'Show the 5 accounts not reviewed' }))
    expect(onSelect).toHaveBeenCalledWith('unreviewed')
    expect(screen.queryByRole('button', { name: /genuine/i })).toBeNull()
  })
  it('says so when nothing has been reviewed or scored', () => {
    render(<DecisionDonut counts={{ spam: 0, genuine: 0, escalate: 0, unreviewed: 0 }} onSelect={() => {}} />)
    expect(screen.getByText('No accounts in this batch yet.')).toBeTruthy()
  })
})
