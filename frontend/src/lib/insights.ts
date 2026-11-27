// Small pure helpers for the Insights, Calibration and Help pages.
import type { CalibrationResult, ModelScores } from '../api/types'

/** A rate from 0 to 1 as a percent: whole numbers stay whole, others get one decimal. */
export function percent(rate: number): string {
  const p = Math.round(rate * 1000) / 10
  return `${Number.isInteger(p) ? p : p.toFixed(1)}%`
}

/** The curve point at exactly this cutoff, or null. */
export function curvePointAt(curve: CalibrationResult['curve'], cutoff: number) {
  return curve.find((p) => Math.abs(p.cutoff - cutoff) < 1e-9) ?? null
}

/** Macro-F1 on each source that was left out of training, in the order the model file records them. */
export function unseenScores(scores: ModelScores): { source: string; f1: number }[] {
  return Object.entries(scores.lodo ?? {}).flatMap(([source, s]) => (typeof s.f1_macro === 'number' ? [{ source, f1: s.f1_macro }] : []))
}
