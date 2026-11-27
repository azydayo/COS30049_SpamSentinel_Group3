// Small formatting helpers: words for labels, readable numbers and feature names.
import type { Label } from '../api/types'

export const LABEL_TEXT: Record<Label, string> = {
  likely_spam: 'Likely spam',
  needs_review: 'Needs review',
  likely_genuine: 'Likely genuine',
}

/** A score from 0 to 1 as a two-decimal number; a missing score (not yet scored) reads "not scored" instead of throwing. */
export function formatScore(score: number | null | undefined): string {
  return typeof score === 'number' && Number.isFinite(score) ? score.toFixed(2) : 'not scored'
}

/** A calendar date such as "2026-10-31" (or the date part of an ISO time) as "Oct 31, 2026", with no timezone shift. */
export function formatDay(value: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(value)
  if (!m) return value
  // Built and printed in UTC, so a viewer west of UTC does not see the day before.
  return new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]))).toLocaleDateString('en', { dateStyle: 'medium', timeZone: 'UTC' })
}

/** A feature value without long tails of decimals; large numbers get thousands separators. */
export function formatValue(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return 'missing'
  if (Number.isInteger(value)) return value.toLocaleString('en')
  return Math.abs(value) >= 100 ? value.toFixed(0) : String(Number(value.toPrecision(3)))
}

/** followers_count -> "Followers count". */
export function featureLabel(name: string): string {
  const text = name.replace(/_/g, ' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}
