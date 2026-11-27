// Table of model versions with the promotion check's result and, for admins, a "Make active" button on passed versions
// that are not active. The switch is confirmed in a dialog because new checks use the chosen version straight away.
import * as Dialog from '@radix-ui/react-dialog'
import { useRef, useState } from 'react'
import { useSwitchModel } from '../../api/hooks'
import type { ModelVersion } from '../../api/types'
import { sourceName } from '../charts/SourceDotPlot'
import { formatDay } from '../../lib/format'
import { unseenScores } from '../../lib/insights'
import { useToast } from '../Toast'
import dialog from '../Dialog.module.css'
import styles from './Insights.module.css'

export function ModelVersions({ versions, isAdmin }: { versions: ModelVersion[]; isAdmin: boolean }) {
  const toast = useToast()
  const switchModel = useSwitchModel()
  // The chosen version stays set while the dialog closes, so its title does not change during the close animation.
  const [target, setTarget] = useState<ModelVersion | null>(null)
  const [open, setOpen] = useState(false)
  // The dialog opens on the safe choice, so Enter does not switch the model by accident.
  const keep = useRef<HTMLButtonElement>(null)

  function confirm() {
    if (!target) return
    switchModel.mutate(target.id, {
      onSuccess: () => { setOpen(false); toast.show(`Model switched to ${target.id}`) },
    })
  }
  return (
    <section className={styles.card} aria-labelledby="versions-title">
      <h2 id="versions-title">Model versions</h2>
      <p className={styles.muted}>
        A version can go live only if it passed the promotion check.{isAdmin ? '' : ' An admin can switch the active version.'}
      </p>
      {versions.length === 0 ? (
        <p className={styles.empty}>No model versions found. Add a model file to the server&apos;s model folder, then reload this page.</p>
      ) : (
      <div className={styles.scroll} tabIndex={0} role="region" aria-label="Model versions table">
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">Version</th><th scope="col">Model</th><th scope="col">Date</th><th scope="col">Features</th>
              <th scope="col">Unseen-source macro-F1</th><th scope="col">Status</th>{isAdmin && <th scope="col">Action</th>}
            </tr>
          </thead>
          <tbody>
            {versions.map((v) => (
              <tr key={v.id}>
                <th scope="row">{v.id}{v.active && <> <span className={`${styles.badge} ${styles.active}`}>Active</span></>}</th>
                <td>{v.model_name}</td>
                <td>{formatDay(v.created)}</td>
                <td>{v.n_features}</td>
                <td>{unseenScores(v.scores).map((s) => `${sourceName(s.source)} ${s.f1.toFixed(3)}`).join(', ') || 'n/a'}</td>
                <td>
                  <span className={`${styles.badge} ${v.status === 'passed' ? styles.passed : styles.rejected}`}>{v.status === 'passed' ? 'Passed' : 'Rejected'}</span>
                  {v.reasons.length > 0 && <ul className={styles.reasons} aria-label={`Reasons for ${v.id}`}>{v.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>}
                </td>
                {isAdmin && (
                  <td>
                    {v.status === 'passed' && !v.active && (
                      <button type="button" className="secondary" onClick={() => { switchModel.reset(); setTarget(v); setOpen(true) }} aria-label={`Make ${v.id} active`}>Make active</button>
                    )}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      )}
      <Dialog.Root open={open} onOpenChange={setOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className={dialog.overlay} />
          <Dialog.Content className={`${dialog.panel} ${styles.dialog}`} onOpenAutoFocus={(e) => { e.preventDefault(); keep.current?.focus() }}>
            <Dialog.Title>Make {target?.id} the active model?</Dialog.Title>
            <Dialog.Description>
              New checks will use this version. Batches you already uploaded keep the scores they have.
            </Dialog.Description>
            {switchModel.error && <div className={styles.alert} role="alert">The model was not switched. {switchModel.error.detail}</div>}
            <div className={styles.row}>
              <button type="button" onClick={confirm} disabled={switchModel.isPending}>{switchModel.isPending ? 'Switching...' : 'Make active'}</button>
              <Dialog.Close asChild><button type="button" className="secondary" ref={keep}>Keep current model</button></Dialog.Close>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </section>
  )
}
