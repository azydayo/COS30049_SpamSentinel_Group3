// Side sheet (Radix Dialog) for one account in a batch: its score, label and main reason, then the moderator's decision
// (Spam, Genuine, Escalate) and notes with a live 500-character counter. Saving shows a toast and refetches the queue.
import * as Dialog from '@radix-ui/react-dialog'
import { useState, type FormEvent } from 'react'
import { useReview } from '../api/hooks'
import type { BatchAccount, Decision, FeatureMeta, ReviewBand as Band } from '../api/types'
import { featureLabel, formatScore } from '../lib/format'
import { LabelTag, ReviewBand } from './ReviewBand'
import { useToast } from './Toast'
import dialog from './Dialog.module.css'
import styles from './ReviewPanel.module.css'

export const NOTES_MAX = 500
export const DECISION_TEXT: Record<Decision, string> = { spam: 'Spam', genuine: 'Genuine', escalate: 'Escalate' }
const DECISIONS: Decision[] = ['spam', 'genuine', 'escalate']
const HELP: Record<Decision, string> = {
  spam: 'Confirmed as spam. Goes into the retraining file.',
  genuine: 'Confirmed as a real account. Goes into the retraining file.',
  escalate: 'Needs someone else to look. Left out of the retraining file.',
}

interface Props {
  batchId: number
  /** The account to review; null closes the sheet. */
  account: BatchAccount | null
  band: Band
  features: FeatureMeta[]
  onClose: () => void
}

export function ReviewPanel({ batchId, account, band, features, onClose }: Props) {
  return (
    <Dialog.Root open={account !== null} onOpenChange={(open) => { if (!open) onClose() }}>
      <Dialog.Portal>
        <Dialog.Overlay className={dialog.overlay} />
        <Dialog.Content className={`${dialog.panel} ${styles.sheet}`}>
          {/* Keyed by row so each account starts from its own saved decision. */}
          {account && <Form key={account.row} batchId={batchId} account={account} band={band} features={features} onClose={onClose} />}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}

function Form({ batchId, account, band, features, onClose }: Omit<Props, 'account'> & { account: BatchAccount }) {
  const review = useReview()
  const toast = useToast()
  const [decision, setDecision] = useState<Decision | null>(account.review?.decision ?? null)
  const [notes, setNotes] = useState(account.review?.notes ?? '')
  const [missing, setMissing] = useState(false)
  const reason = account.top_feature ? features.find((f) => f.name === account.top_feature) : undefined
  const left = NOTES_MAX - notes.length

  function save(e: FormEvent) {
    e.preventDefault()
    if (!decision) return setMissing(true)
    review.mutate({ batchId, row: account.row, decision, notes }, {
      onSuccess: () => { toast.show('Decision saved'); onClose() },
    })
  }

  return (
    <form onSubmit={save} noValidate>
      <Dialog.Title className={styles.title}>Review account {account.account_ref ?? `in row ${account.row}`}</Dialog.Title>
      <Dialog.Description className={styles.muted}>Row {account.row}. Choose a decision and, if useful, leave a note for the team.</Dialog.Description>

      <p className={styles.scoreLine}>
        <LabelTag label={account.label} large />
        <span className={styles.score}>Spam score {formatScore(account.spam_score)}</span>
      </p>
      <ReviewBand band={band} score={account.spam_score} />
      <p className={styles.reason}>
        <strong>Main reason:</strong>{' '}
        {account.top_feature ? <>{featureLabel(account.top_feature)}{reason ? ` (${reason.description})` : ''}</> : 'not recorded'}
      </p>

      <fieldset className={styles.group} aria-describedby={missing ? 'decision-error' : undefined}>
        <legend>Decision</legend>
        {DECISIONS.map((d) => (
          <label key={d} className={styles.option}>
            <input type="radio" name="decision" value={d} checked={decision === d} onChange={() => { setDecision(d); setMissing(false) }} />
            <span><strong>{DECISION_TEXT[d]}</strong><span className={styles.muted}> {HELP[d]}</span></span>
          </label>
        ))}
        {missing && <p className="field-error" id="decision-error">Choose Spam, Genuine or Escalate.</p>}
      </fieldset>

      <label htmlFor="review-notes">Notes (optional)</label>
      <textarea id="review-notes" rows={5} maxLength={NOTES_MAX} value={notes} onChange={(e) => setNotes(e.target.value)} aria-describedby="notes-count" />
      <p id="notes-count" className={styles.muted}>{notes.length} of {NOTES_MAX} characters used</p>
      {/* Stable live region: it only has text once 50 or fewer characters are left, so typing is not announced before that. */}
      <p className={styles.countLow} role="status" aria-live="polite">{left <= 50 ? `${left} character${left === 1 ? '' : 's'} left` : ''}</p>

      {review.error && <div className={styles.alert} role="alert">{review.error.detail}</div>}
      <div className={styles.actions}>
        <button type="submit" disabled={review.isPending}>{review.isPending ? 'Saving...' : 'Save decision'}</button>
        <Dialog.Close asChild><button type="button" className="secondary">Cancel</button></Dialog.Close>
      </div>
    </form>
  )
}
