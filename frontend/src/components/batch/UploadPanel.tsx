// Upload step of the batch page: a drop zone, the browser-side check (preview, missing columns, row errors) and the
// upload button. Nothing is sent until the check says at least one row is valid.
import { useEffect, useRef, useState, type DragEvent } from 'react'
import { useUploadBatch } from '../../api/hooks'
import type { FeatureMeta } from '../../api/types'
import { checkCsvFile, type CsvCheck } from '../../lib/csv'
import { RowErrors } from './RowErrors'
import styles from './UploadPanel.module.css'

export function UploadPanel({ features, onUploaded }: { features: FeatureMeta[]; onUploaded: (id: number) => void }) {
  const upload = useUploadBatch()
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [check, setCheck] = useState<CsvCheck | null>(null)
  const [checking, setChecking] = useState(false)
  const [dragging, setDragging] = useState(false)

  // Check each newly chosen file in the browser; a stale result for an earlier file is dropped.
  useEffect(() => {
    if (!file) return
    let current = true
    setChecking(true)
    checkCsvFile(file, features.map((f) => f.name), features).then((r) => {
      if (current) { setCheck(r); setChecking(false) }
    })
    return () => { current = false }
  }, [file, features])

  function choose(f: File | undefined) {
    upload.reset()
    setCheck(null)
    setFile(f ?? null)
  }
  function onDrop(e: DragEvent) {
    e.preventDefault()
    setDragging(false)
    choose(e.dataTransfer.files[0])
  }
  function send() {
    if (!file) return
    upload.mutate(file, {
      onSuccess: (r) => {
        choose(undefined)
        if (input.current) input.current.value = ''
        onUploaded(r.id)
      },
    })
  }

  const serverError = upload.error
  return (
    <section className={styles.card} aria-labelledby="upload-title">
      <h2 id="upload-title">Add a batch</h2>
      <p className={styles.hint}>
        One row per account, with one column for each of the model&apos;s {features.length} features, named exactly like the features.
        An optional <code>account_ref</code> column keeps your own label for each account. UTF-8, comma or semicolon separated, up to 4 MB.
      </p>
      <div className={`${styles.drop} ${dragging ? styles.dragging : ''}`}
        onDragOver={(e) => { e.preventDefault(); setDragging(true) }} onDragLeave={() => setDragging(false)} onDrop={onDrop}>
        <label htmlFor="csv-file">Drop a CSV file here, or choose one</label>
        <input id="csv-file" ref={input} type="file" accept=".csv,text/csv" onChange={(e) => choose(e.target.files?.[0])} />
      </div>

      {checking && <p role="status">Checking {file?.name}...</p>}
      {check && file && (
        <div className={styles.result}>
          {check.fileError && <div className={styles.alert} role="alert">{check.fileError}</div>}
          {check.missingColumns.length > 0 && (
            <div className={styles.alert} role="alert">
              Missing {check.missingColumns.length === 1 ? 'column' : 'columns'}: {check.missingColumns.join(', ')}.
              Add {check.missingColumns.length === 1 ? 'it' : 'them'} to the header row and choose the file again.
            </div>
          )}
          {!check.fileError && check.missingColumns.length === 0 && (
            <p role="status" className={check.ok ? styles.okLine : styles.badLine}>
              {check.ok
                ? `${file.name}: ${check.rowCount.toLocaleString('en')} account${check.rowCount === 1 ? '' : 's'} ready to score.`
                : `${file.name}: no valid rows, so nothing can be scored.`}
              {check.rejectedTotal > 0 && ` ${check.rejectedTotal.toLocaleString('en')} problem${check.rejectedTotal === 1 ? '' : 's'} found; rows with problems are skipped.`}
            </p>
          )}
          <RowErrors errors={check.rowErrors} total={check.rejectedTotal} />
          {check.preview.length > 0 && check.missingColumns.length === 0 && (
            <div className={styles.scroll} tabIndex={0} role="region" aria-label="Preview of the first rows">
              <table className={styles.table}>
                <caption>First {check.preview.length} rows</caption>
                <thead><tr>{check.columns.map((c) => <th key={c} scope="col">{c}</th>)}</tr></thead>
                <tbody>{check.preview.map((r, i) => <tr key={i}>{check.columns.map((c) => <td key={c}>{r[c]}</td>)}</tr>)}</tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {serverError && (
        <div className={styles.alert} role="alert">
          {serverError.detail}
          {serverError.rows && <RowErrors errors={serverError.rows} total={serverError.rows.length} />}
        </div>
      )}
      <div>
        <button type="button" onClick={send} disabled={!check?.ok || checking || upload.isPending}>
          {upload.isPending ? 'Uploading...' : 'Upload and score'}
        </button>
      </div>
    </section>
  )
}
