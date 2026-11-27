// List of CSV row problems (row number, column, what is wrong), used for the browser check and for server answers.
import type { RowError } from '../../api/types'
import styles from './UploadPanel.module.css'

export function RowErrors({ errors, total }: { errors: RowError[]; total: number }) {
  if (errors.length === 0) return null
  return (
    <div>
      <ul className={styles.errors} aria-label="Row problems">
        {errors.map((e, i) => <li key={i}>Row {e.row}, {e.field}: {e.detail}</li>)}
      </ul>
      {total > errors.length && <p className={styles.hint}>Showing the first {errors.length} of {total.toLocaleString('en')} problems.</p>}
    </div>
  )
}
