// Regression tests for the model switch dialog (R17 and review): its title never loses the version while it closes,
// and it opens with focus on the safe choice. The switch hook and toasts are stand-ins.
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ModelVersion } from '../../api/types'

vi.mock('../../api/hooks', () => ({
  useSwitchModel: () => ({ mutate: vi.fn(), reset: vi.fn(), isPending: false, error: null }),
}))
vi.mock('../Toast', () => ({ useToast: () => ({ show: vi.fn() }) }))
vi.mock('../charts/plotly', () => ({ useChartTheme: () => ({}), baseLayout: () => ({}), axis: () => ({}), plotConfig: {}, Plot: () => null }))

import { ModelVersions } from './ModelVersions'

const version = (id: string, active: boolean): ModelVersion => ({
  id, active, model_name: 'LogisticRegression', created: '2026-11-26T00:00:00Z', n_features: 38, status: 'passed', reasons: [],
  scores: {},
} as unknown as ModelVersion)
const versions = [version('a2-final', true), version('a2-tuned', false)]

afterEach(cleanup)

describe('ModelVersions dialog', () => {
  it('opens with focus on "Keep current model"', () => {
    render(<ModelVersions versions={versions} isAdmin />)
    fireEvent.click(screen.getByRole('button', { name: 'Make a2-tuned active' }))
    expect(document.activeElement?.textContent).toBe('Keep current model')
  })

  it('keeps the version in the title while the dialog plays its closing animation', async () => {
    // Give the open and closed states different animation names, so Radix keeps the closing dialog mounted until its
    // animation ends, as it does in the browser (jsdom runs no CSS animations).
    const real = window.getComputedStyle.bind(window)
    const spy = vi.spyOn(window, 'getComputedStyle').mockImplementation((el: Element, pseudo?: string | null) => {
      const style = real(el, pseudo)
      if (el.getAttribute('role') !== 'dialog') return style
      // Radix keeps this object and reads it again later, so the name follows the element's current state.
      const animationName = () => (el.getAttribute('data-state') === 'open' ? 'enter' : 'exit')
      return new Proxy(style, { get: (target, key) => (key === 'animationName' ? animationName() : Reflect.get(target, key, target)) })
    })
    try {
      render(<ModelVersions versions={versions} isAdmin />)
      fireEvent.click(screen.getByRole('button', { name: 'Make a2-tuned active' }))
      await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Keep current model' })) })

      const closing = document.querySelector("[role='dialog'][data-state='closed']")
      expect(closing).not.toBeNull() // still mounted: the closing animation is running
      expect(closing!.querySelector('h2')!.textContent).toBe('Make a2-tuned the active model?')

      // End the closing animation (jsdom has no AnimationEvent or CSS.escape, so both are supplied here).
      vi.stubGlobal('CSS', { escape: (value: string) => value })
      const end = Object.assign(new Event('animationend'), { animationName: 'exit' })
      await act(async () => { closing!.dispatchEvent(end) })
      expect(document.querySelector("[role='dialog']")).toBeNull()
    } finally {
      spy.mockRestore()
      vi.unstubAllGlobals()
    }
  })
})
