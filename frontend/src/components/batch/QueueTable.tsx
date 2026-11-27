// The triage queue: one row per account with score (figure and review band track), label in words, main reason and
// decision. Score is sortable; every row has a Review button (rows themselves are not clickable) so the queue works by keyboard.
import type { BatchAccount, ReviewBand } from '../../api/types'
import { featureLabel } from '../../lib/format'
import { LabelTag, ScoreCell } from '../ReviewBand'
import { DECISION_TEXT } from '../ReviewPanel'
import styles from './QueueTable.module.css'

export function QueueTable({ accounts, band, sort, onToggleSort, onReview }: {
  accounts: BatchAccount[]
  band: ReviewBand
  sort: 'score_desc' | 'score_asc'
  onToggleSort: () => void
  onReview: (a: BatchAccount) => void
}) {
  return (
    <div className={styles.scroll} tabIndex={0} role="region" aria-label="Queue table">
      <table className={styles.table}>
        <caption className="visually-hidden">Accounts in this batch</caption>
        <thead>
          <tr>
            <th scope="col" className={styles.num}>Row</th>
            <th scope="col">Account</th>
            <th scope="col" aria-sort={sort === 'score_desc' ? 'descending' : 'ascending'}>
              <button type="button" className={styles.sort} onClick={onToggleSort}>
                Spam score {sort === 'score_desc' ? '(highest first)' : '(lowest first)'}
              </button>
            </th>
            <th scope="col">Label</th>
            <th scope="col">Main reason</th>
            <th scope="col">Decision</th>
            <th scope="col"><span className="visually-hidden">Action</span></th>
          </tr>
        </thead>
        <tbody>
          {accounts.map((a) => (
            <tr key={a.row} className={a.review ? styles.done : undefined}>
              <td className={styles.num}>{a.row}</td>
              <td className={styles.account}>{a.account_ref ?? <span className={styles.muted}>none</span>}</td>
              <td><ScoreCell score={a.spam_score} band={band} /></td>
              <td><LabelTag label={a.label} /></td>
              <td>{a.top_feature ? featureLabel(a.top_feature) : <span className={styles.muted}>none</span>}</td>
              <td>{a.review ? <span className={styles.decision}>{DECISION_TEXT[a.review.decision]}</span> : <span className={styles.muted}>Not reviewed</span>}</td>
              <td className={styles.action}>
                <button type="button" className="secondary" onClick={() => onReview(a)}
                  aria-label={`${a.review ? 'Change decision for' : 'Review'} row ${a.row}${a.account_ref ? `, ${a.account_ref}` : ''}`}>
                  {a.review ? 'Change' : 'Review'}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
