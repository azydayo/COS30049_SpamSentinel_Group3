// The SpamSentinel mark: a small score track with the hatched review band and the ink needle, drawn from the tokens.
// Decorative (the name is always beside it). The favicon (public/favicon.svg) is the same drawing.
import styles from './BrandMark.module.css'

export function BrandMark() {
  return (
    <span className={styles.mark} aria-hidden="true">
      <span className={styles.band} />
      <span className={styles.needle} />
    </span>
  )
}
