// Calibration card: upload a labelled CSV, see the curve and the suggested cutoff, then save it as your own cutoff or clear it.
// The file is checked in the browser first (feature columns and a label column), then the server scores it with the active model.
import { useEffect, useRef, useState } from 'react'
import { useCalibration, useModel, useSettings } from '../../api/hooks'
import type { FeatureMeta } from '../../api/types'
import { CalibrationCurve } from '../charts/CalibrationCurve'
import { RowErrors } from '../batch/RowErrors'
import { ReviewBand } from '../ReviewBand'
import { useToast } from '../Toast'
import { checkCsvFile, type CsvCheck } from '../../lib/csv'
import { formatScore } from '../../lib/format'
import { percent } from '../../lib/insights'
import upload from '../batch/UploadPanel.module.css'
import styles from './Insights.module.css'

export function Calibration({ features }: { features: FeatureMeta[] }) {
  const toast = useToast()
  const model = useModel()
  const calibrate = useCalibration()
  const settings = useSettings()
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [check, setCheck] = useState<CsvCheck | null>(null)

  // Check each newly chosen file; a stale answer for an earlier file is dropped. Once checked, the input is emptied so
  // choosing the same file again (after fixing it) runs the check again; the status line keeps the file's name.
  useEffect(() => {
    if (!file) return
    let current = true
    checkCsvFile(file, [...features.map((f) => f.name), 'label'], features).then((r) => {
      if (!current) return
      setCheck(r)
      if (input.current) input.current.value = ''
    })
    return () => { current = false }
  }, [file, features])

  // A suggestion belongs to the model that scored the file: drop it when another version becomes active.
  const version = model.data?.version
  const seenVersion = useRef(version)
  const { reset } = calibrate
  useEffect(() => {
    if (version !== undefined && seenVersion.current !== undefined && version !== seenVersion.current) reset()
    if (version !== undefined) seenVersion.current = version
  }, [version, reset])

  function choose(f: File | undefined) {
    calibrate.reset()
    setCheck(null)
    // A new File object each time, so the check runs again even for the same file.
    setFile(f ?? null)
  }
  function save(cutoff: number | null) {
    settings.mutate(cutoff, { onSuccess: () => toast.show(cutoff === null ? 'Cutoff cleared' : 'Cutoff saved') })
  }

  const result = calibrate.data
  const info = model.data
  const missing = check?.missingColumns ?? []
  return (
    <section className={styles.card} aria-labelledby="calibration-title">
      <h2 id="calibration-title">Calibration</h2>
      <p className={styles.muted}>
        The model ranks accounts well, but the best cutoff can differ between communities. Upload accounts you have already labelled and the page suggests
        the lowest cutoff that keeps false alarms at 10% or less. The CSV needs the model&apos;s {features.length} feature columns and a <code>label</code> column
        (0 = genuine, 1 = spam), at least 50 rows with both labels, UTF-8, up to 4 MB.
      </p>
      <div className={upload.drop}>
        <label htmlFor="calibration-file">Choose a labelled CSV file</label>
        <input id="calibration-file" ref={input} type="file" accept=".csv,text/csv" onChange={(e) => choose(e.target.files?.[0])} />
      </div>
      {check?.fileError && <div className={styles.alert} role="alert">{check.fileError}</div>}
      {missing.length > 0 && (
        <div className={styles.alert} role="alert">
          Missing {missing.length === 1 ? 'column' : 'columns'}: {missing.join(', ')}. Add {missing.length === 1 ? 'it' : 'them'} to the header row and choose the file again.
        </div>
      )}
      {check && !check.fileError && missing.length === 0 && (
        <>
          <p role="status" className={check.ok ? styles.ok : styles.alert}>
            {check.ok ? `${file?.name}: ${check.rowCount.toLocaleString('en')} rows ready.` : `${file?.name}: no valid rows.`}
            {check.rejectedTotal > 0 && ` ${check.rejectedTotal.toLocaleString('en')} problem${check.rejectedTotal === 1 ? '' : 's'} found; rows with problems are skipped.`}
          </p>
          <RowErrors errors={check.rowErrors} total={check.rejectedTotal} />
        </>
      )}
      <div>
        <button type="button" onClick={() => file && calibrate.mutate(file)} disabled={!check?.ok || calibrate.isPending}>
          {calibrate.isPending ? 'Calculating...' : 'Suggest a cutoff'}
        </button>
      </div>
      {calibrate.error && (
        <div className={styles.alert} role="alert">
          {calibrate.error.detail}
          {calibrate.error.rows && <RowErrors errors={calibrate.error.rows} total={calibrate.error.rows.length} />}
        </div>
      )}

      {result && (
        <div className={styles.inner} aria-live="polite">
          <h3>Suggested cutoff: {result.suggested_cutoff.toFixed(2)}</h3>
          {/* Saving labels by the band cutoff +/- 0.15, so the rates are shown for the two labels a person sees, not the cutoff alone. */}
          <p>
            Saved, it gives the review band {formatScore(result.review_band.low)} to {formatScore(result.review_band.high)}. On {result.n.toLocaleString('en')} accounts:
          </p>
          <dl className={styles.rates}>
            <div>
              <dt>Labelled likely spam</dt>
              <dd>score above {formatScore(result.labelled_spam.threshold)}: {percent(result.labelled_spam.false_alarm_rate)} of genuine accounts, {percent(result.labelled_spam.tpr)} of spam accounts</dd>
            </div>
            <div>
              <dt>Labelled spam or sent to a person</dt>
              <dd>score {formatScore(result.flagged_or_review.threshold)} or more: {percent(result.flagged_or_review.false_alarm_rate)} of genuine accounts, {percent(result.flagged_or_review.tpr)} of spam accounts</dd>
            </div>
          </dl>
          {result.meets_target
            ? <p className={styles.ok}>At the cutoff itself, {percent(result.false_alarm_rate)} of genuine accounts score at or above it (target: 10% or less).</p>
            : <p className={styles.warn}>No cutoff keeps false alarms at 10% or less on this sample. At the cutoff itself, {percent(result.false_alarm_rate)} of genuine accounts score at or above it.</p>}
          {result.warnings.map((w) => <p key={w} className={styles.warn}>{w}</p>)}
          {result.rejected_total > 0 && (
            <details>
              <summary>{result.rejected_total.toLocaleString('en')} row problem{result.rejected_total === 1 ? '' : 's'} (rows skipped)</summary>
              <RowErrors errors={result.rejected_rows} total={result.rejected_total} />
            </details>
          )}
          <CalibrationCurve curve={result.curve} suggested={result.suggested_cutoff} />
          <div className={styles.row}>
            <button type="button" onClick={() => save(result.suggested_cutoff)} disabled={settings.isPending}>Save cutoff</button>
          </div>
        </div>
      )}

      <div className={styles.inner}>
        <h3>Your review band</h3>
        {info ? (
          <>
            <p>{info.user_cutoff == null ? "You are using the model's own band." : `You are using your saved cutoff of ${info.user_cutoff.toFixed(2)}.`}</p>
            <ReviewBand band={info.review_band} />
          </>
        ) : <p role="status">Loading your band...</p>}
        {settings.error && <div className={styles.alert} role="alert">The cutoff was not saved. {settings.error.detail}</div>}
        <div className={styles.row}>
          <button type="button" className="secondary" onClick={() => save(null)} disabled={settings.isPending || info?.user_cutoff == null}>Clear cutoff</button>
        </div>
      </div>
    </section>
  )
}
