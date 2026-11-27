// The review band drawn as a track, the one treatment used wherever a score appears: a highlighter fill with diagonal
// hatching and an edge rule each side, and an ink needle for the account's score. ReviewBand is the full track with words;
// ScoreCell is the score figure with a small track (queue rows, dashboard); LabelTag is a label in words with a swatch
// (the Needs review swatch is the hatched band). The charts draw the same band from charts/band.ts.
import type { Label, ReviewBand as Band } from '../api/types'
import { bandBox, trackPercent } from '../lib/band'
import { formatScore, LABEL_TEXT } from '../lib/format'
import styles from './ReviewBand.module.css'

export function ReviewBand({ band, score }: { band: Band; score?: number }) {
  return (
    <div className={styles.wrap}>
      <div className={styles.track} role="img"
        aria-label={`Review band from ${formatScore(band.low)} to ${formatScore(band.high)}${score === undefined ? '' : `, score ${formatScore(score)}`}`}>
        <div className={styles.band} style={bandBox(band)} />
        {score !== undefined && <div className={styles.needle} style={{ left: trackPercent(score) }} />}
      </div>
      <div className={styles.ends} aria-hidden="true"><span>0 genuine</span><span>1 spam</span></div>
      <p className={styles.caption}>
        <span className={styles.key} aria-hidden="true" />
        Review band {formatScore(band.low)} to {formatScore(band.high)}: scores inside it need a person to decide.
      </p>
    </div>
  )
}

/** A score in a table cell: the figure (read by screen readers) and a small track showing where it falls against the band.
 * A missing score shows "not scored" and no needle rather than breaking the page. */
export function ScoreCell({ score, band }: { score: number | null | undefined; band: Band }) {
  if (typeof score !== 'number') return <span className={styles.cell}><span className={styles.figure}>{formatScore(score)}</span></span>
  return (
    <span className={styles.cell}>
      <span className={styles.figure}>{formatScore(score)}</span>
      <span className={`${styles.track} ${styles.mini}`} aria-hidden="true">
        <span className={styles.band} style={bandBox(band)} />
        <span className={styles.needle} style={{ left: trackPercent(score) }} />
      </span>
    </span>
  )
}

/** A label in words, with a swatch in its chart colour (hatched for Needs review). */
export function LabelTag({ label, large = false }: { label: Label; large?: boolean }) {
  return (
    <span className={`${styles.tag} ${styles[label]} ${large ? styles.large : ''}`}>
      <span className={styles.swatch} aria-hidden="true" />
      {LABEL_TEXT[label]}
    </span>
  )
}
