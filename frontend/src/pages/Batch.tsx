// Batch triage page: upload a CSV, watch it being scored, then work through the queue. A histogram of scores sits above
// the queue (click a bar to filter), the queue has filters, sorting and paging, and a side sheet records each decision.
import * as Dialog from '@radix-ui/react-dialog'
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'
import { exportBatch, useBatch, useBatchProgress, useBatches, useBatchHistogram, useDeleteBatch, useModel } from '../api/hooks'
import type { BatchAccount, BatchListItem, BatchQuery, Decision, Label } from '../api/types'
import { binOfRange, ScoreHistogram, type ScoreRange } from '../components/charts/ScoreHistogram'
import { QueueTable } from '../components/batch/QueueTable'
import { RowErrors } from '../components/batch/RowErrors'
import { UploadPanel } from '../components/batch/UploadPanel'
import { DECISION_TEXT, ReviewPanel } from '../components/ReviewPanel'
import { useToast } from '../components/Toast'
import { formatScore, LABEL_TEXT } from '../lib/format'
import dialog from '../components/Dialog.module.css'
import styles from './Batch.module.css'

const PAGE_SIZE = 25
const POLL_MS = 2000
const SEARCH_DELAY_MS = 300

const batchName = (b: BatchListItem) =>
  `${b.name ?? `Uploaded batch ${b.id}`} (${b.total.toLocaleString('en')} accounts, ${new Date(b.created).toLocaleString('en', { dateStyle: 'medium', timeStyle: 'short' })})`

/** Save a Blob under a file name by clicking a temporary link. */
function download(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  URL.revokeObjectURL(url)
}

export default function Batch() {
  const qc = useQueryClient()
  const toast = useToast()
  const model = useModel()
  const batches = useBatches()
  const deleteBatch = useDeleteBatch()

  // The Dashboard links here with ?batch=<id>, optionally &decision=<spam|genuine|escalate|unreviewed> or &row=<row>
  // (open that account's review panel) or &min=&max=&exclusive= (a score range). The filters are read once; row is dropped when the panel has opened.
  const [params, setParams] = useSearchParams()
  const linked = useLocation().state as { account?: BatchAccount } | null
  const [chosen, setChosen] = useState<number | null>(() => Number(params.get('batch')) || null)
  const [fresh, setFresh] = useState<number | null>(null) // just uploaded: read the progress stream before anything else asks for it
  const [label, setLabel] = useState<Label | ''>('')
  const [reviewed, setReviewed] = useState<'' | 'yes' | 'no' | Decision>(() => {
    const d = params.get('decision')
    return d === 'unreviewed' ? 'no' : d === 'spam' || d === 'genuine' || d === 'escalate' ? d : ''
  })
  const [range, setRange] = useState<ScoreRange | null>(() => {
    const min = params.get('min'), max = params.get('max') // a histogram bar chosen on the Dashboard
    return min?.trim() && max?.trim() && Number.isFinite(Number(min)) && Number.isFinite(Number(max))
      ? { min: Number(min), max: Number(max), exclusive: params.get('exclusive') === '1' } : null
  })
  const [sort, setSort] = useState<'score_desc' | 'score_asc'>('score_desc')
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('') // what is typed
  const [q, setQ] = useState('') // what is sent, after a short pause
  const [reviewing, setReviewing] = useState<BatchAccount | null>(null)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const headingRef = useRef<HTMLHeadingElement>(null)
  const focusAfterDelete = useRef<'queue' | 'upload' | null>(null)
  const [exporting, setExporting] = useState<'review' | 'retraining' | null>(null)
  const keepBatch = useRef<HTMLButtonElement>(null) // the delete dialog opens on the safe choice

  const list = batches.data ?? []
  const selectedId = chosen !== null && (chosen === fresh || list.some((b) => b.id === chosen)) ? chosen : list[0]?.id
  const item = list.find((b) => b.id === selectedId)
  const needsScoring = selectedId !== undefined && (fresh === selectedId || (item !== undefined && item.status !== 'done'))
  const progress = useBatchProgress(selectedId, needsScoring)
  const ready = !needsScoring || progress.phase === 'done' || progress.phase === 'fallback'

  const query: BatchQuery = {
    sort, page, page_size: PAGE_SIZE,
    ...(label ? { label } : {}),
    ...(reviewed === 'yes' || reviewed === 'no' ? { reviewed: reviewed === 'yes' } : reviewed ? { decision: reviewed } : {}),
    ...(range ? { min_score: range.min, max_score: range.max, ...(range.exclusive ? { max_exclusive: true } : {}) } : {}),
    ...(q ? { q } : {}),
  }
  const detail = useBatch(selectedId, query, {
    enabled: ready, keepPrevious: true,
    // A batch another request is still scoring answers with partial results: ask again until it is done.
    refetchInterval: (d) => (d && d.summary.status !== 'done' ? POLL_MS : false),
  })
  const summary = detail.data?.summary
  const finished = summary?.status === 'done'
  const scoring = needsScoring && !finished
  // The chart counts scored rows only, so while the batch is scored it is asked again every 2 seconds; it stops when done.
  const histogram = useBatchHistogram(selectedId, finished || scoring, 20, scoring ? POLL_MS : false)

  // Send the search after the typing pauses, and start again from page 1.
  useEffect(() => {
    const t = window.setTimeout(() => { setQ(search.trim()); setPage(1) }, SEARCH_DELAY_MS)
    return () => window.clearTimeout(t)
  }, [search])

  useEffect(() => {
    if (progress.phase === 'done' && fresh === selectedId) setFresh(null)
  }, [progress.phase, fresh, selectedId])
  useEffect(() => {
    if (finished && item && item.status !== 'done') {
      void qc.invalidateQueries({ queryKey: ['batches'] })
    }
  }, [finished, item, qc])

  const accounts = detail.data?.accounts ?? []

  // Open the review panel for a linked account once its batch is shown; then take the link parameters off the address.
  useEffect(() => {
    const row = Number(params.get('row'))
    if (!row || selectedId === undefined || selectedId !== Number(params.get('batch'))) return
    const account = linked?.account?.row === row ? linked.account : accounts.find((a) => a.row === row)
    if (!account) return
    setReviewing(account)
    setParams({}, { replace: true })
  }, [params, linked, accounts, selectedId, setParams])
  useEffect(() => {
    if (params.has('decision') || params.has('min') || (params.has('batch') && !params.has('row'))) setParams({}, { replace: true })
  }, [params, setParams])
  const pages = Math.max(1, Math.ceil((detail.data?.total_matching ?? 0) / PAGE_SIZE))
  // The band this batch was scored with (fixed on the server when scoring started), so a cutoff saved later never puts
  // the needle of a "Likely spam" row inside the drawn band. Only a batch not yet claimed falls back to the user's band now.
  const band = summary?.review_band ?? item?.review_band ?? model.data?.review_band
  const filtered = Boolean(label || reviewed || range || q)

  function change<T>(set: (v: T) => void, value: T) {
    set(value)
    setPage(1)
  }
  function select(id: number | null) {
    setChosen(id)
    setLabel(''); setReviewed(''); setRange(null); setPage(1); setSearch(''); setQ('')
  }
  async function doExport(format: 'review' | 'retraining') {
    if (selectedId === undefined) return
    setExporting(format)
    try {
      download(await exportBatch(selectedId, format), `batch-${selectedId}-${format}.csv`)
    } catch (e) {
      toast.show((e as { detail?: string }).detail ?? 'The export failed. Try again.', 'error')
    } finally {
      setExporting(null)
    }
  }
  function remove() {
    if (selectedId === undefined) return
    const id = selectedId
    focusAfterDelete.current = list.some((b) => b.id !== id) ? 'queue' : 'upload'
    deleteBatch.mutate(id, {
      onSuccess: () => {
        qc.setQueryData<BatchListItem[]>(['batches'], (old) => old?.filter((b) => b.id !== id))
        setConfirmDelete(false); select(null); setFresh(null); toast.show('Batch deleted') },
    })
  }

  if (model.isLoading) return <p role="status">Loading the model description...</p>
  if (model.isError || !model.data) {
    return <div className={styles.alert} role="alert">{model.error?.detail ?? 'Could not load the model.'} Reload the page to try again.</div>
  }

  const scoredNow = progress.phase === 'streaming' && progress.total > 0 ? progress.scored : summary?.scored ?? 0
  const totalNow = progress.phase === 'streaming' && progress.total > 0 ? progress.total : summary?.total ?? item?.total ?? 0
  return (
    <>
      <h1>Batch triage</h1>
      <p className={styles.lead}>Work down the queue from the highest spam score and record a decision for each account. Add a batch by uploading a CSV below. Batches are deleted once they are 24 hours old (see Help).</p>

      <section className={styles.section} aria-labelledby="batch-title">
        <h2 id="batch-title" ref={headingRef} tabIndex={-1}>Queue</h2>
        {batches.isLoading && <p role="status">Loading your batches...</p>}
        {batches.isError && <div className={styles.alert} role="alert">Could not load your batches. {batches.error.detail} Reload the page to try again.</div>}
        {batches.data && list.length === 0 && (
          <div className={styles.empty}><p>No batches yet. To start triaging, upload a CSV under Add a batch below.</p></div>
        )}
        {list.length > 0 && (
          <div className={styles.toolbar}>
            <div className={styles.grow}>
              <label htmlFor="batch-select">Batch</label>
              <select id="batch-select" value={selectedId ?? ''} onChange={(e) => select(Number(e.target.value))}>
                {list.map((b) => <option key={b.id} value={b.id}>{batchName(b)}</option>)}
              </select>
            </div>
            <button type="button" className="secondary" onClick={() => setConfirmDelete(true)} disabled={selectedId === undefined}>Delete batch</button>
          </div>
        )}

        {scoring && (
          <div className={styles.progress}>
            <progress max={totalNow || 1} value={scoredNow} aria-label="Scoring progress" />
            <p role="status">
              Scoring {scoredNow.toLocaleString('en')} of {totalNow.toLocaleString('en')} accounts
              {progress.phase === 'fallback' && '. Live updates stopped, so this page checks every 2 seconds'}.
            </p>
            {progress.message && <p className={styles.muted}>{progress.message}</p>}
          </div>
        )}
        {detail.isError && <div className={styles.alert} role="alert">Could not load this batch. {detail.error.detail} Choose the batch again or reload the page.</div>}

        {summary && (
          <div className={styles.summary}>
            <p className={styles.counts}>
              {(['likely_spam', 'needs_review', 'likely_genuine'] as Label[]).map((l) => (
                <span key={l}><strong>{summary.counts[l].toLocaleString('en')}</strong> {LABEL_TEXT[l].toLowerCase()}</span>
              ))}
              <span><strong>{summary.reviewed.toLocaleString('en')}</strong> of {summary.total.toLocaleString('en')} reviewed</span>
            </p>
            <p className={styles.muted}>
              Model {summary.model_version ?? 'not yet used'}.{summary.review_band && ` Scored with band ${formatScore(summary.review_band.low)}–${formatScore(summary.review_band.high)}.`} Expires {new Date(summary.expires_at).toLocaleString('en', { dateStyle: 'medium', timeStyle: 'short' })}.
            </p>
            {summary.rejected_total > 0 && (
              <details>
                <summary>{summary.rejected_total.toLocaleString('en')} row problem{summary.rejected_total === 1 ? '' : 's'} found at upload (rows skipped)</summary>
                <RowErrors errors={summary.rejected_rows} total={summary.rejected_total} />
              </details>
            )}
          </div>
        )}

        {(finished || scoring) && band && (
          <div className={styles.card}>
            {histogram.isError ? <div className={styles.alert} role="alert">Could not load the chart. {histogram.error.detail}</div>
              : histogram.data ? <ScoreHistogram bins={histogram.data.bins} band={band} selected={range} onSelectRange={(r) => change(setRange, r)} />
              : <p role="status">Loading the chart...</p>}
          </div>
        )}

        {summary && (
          <div className={styles.card}>
            <div className={styles.filters}>
              <div>
                <label htmlFor="f-label">Label</label>
                <select id="f-label" value={label} onChange={(e) => change(setLabel, e.target.value as Label | '')}>
                  <option value="">All labels</option>
                  {(['likely_spam', 'needs_review', 'likely_genuine'] as Label[]).map((l) => <option key={l} value={l}>{LABEL_TEXT[l]}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="f-reviewed">Decision</label>
                <select id="f-reviewed" value={reviewed} onChange={(e) => change(setReviewed, e.target.value as '' | 'yes' | 'no' | Decision)}>
                  <option value="">Reviewed and not reviewed</option>
                  <option value="no">Not reviewed yet</option>
                  <option value="yes">Reviewed (any decision)</option>
                  {(['spam', 'genuine', 'escalate'] as Decision[]).map((d) => <option key={d} value={d}>Marked {DECISION_TEXT[d].toLowerCase()}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="f-search">Search account reference</label>
                <input id="f-search" type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
              </div>
            </div>
            {range && (
              <p className={styles.chip}>
                Showing scores {formatScore(range.min)} to {formatScore(range.max)}{histogram.data && binOfRange(histogram.data.bins, range) !== -1 ? ' (one bar of the chart)' : ''}.{' '}
                <button type="button" className="secondary" onClick={() => change(setRange, null)}>Clear score filter</button>
              </p>
            )}

            {!detail.data ? <p role="status">Loading accounts...</p> : accounts.length === 0 ? (
              <p className={styles.empty}>
                {q ? 'No account in this batch matches that reference. Check the spelling or clear the search.' : filtered ? 'No accounts match these filters. Change or clear them to see more.' : 'No accounts in this batch yet.'}
              </p>
            ) : (
              <QueueTable accounts={accounts} band={band ?? model.data.review_band} sort={sort} onToggleSort={() => change(setSort, sort === 'score_desc' ? 'score_asc' : 'score_desc')} onReview={setReviewing} />
            )}
            <nav className={styles.pager} aria-label="Queue pages">
              <button type="button" className="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
              <span>Page {page} of {pages} ({(detail.data?.total_matching ?? 0).toLocaleString('en')} accounts)</span>
              <button type="button" className="secondary" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
            </nav>
          </div>
        )}

        {finished && selectedId !== undefined && (
          <div className={styles.card}>
            <h3>Export</h3>
            <div className={styles.exports}>
              <button type="button" className="secondary" disabled={exporting !== null} onClick={() => void doExport('review')}>
                {exporting === 'review' ? 'Preparing...' : 'Download review CSV'}
              </button>
              <button type="button" className="secondary" disabled={exporting !== null} aria-describedby="retrain-hint" title="Only rows marked Spam or Genuine are included"
                onClick={() => void doExport('retraining')}>
                {exporting === 'retraining' ? 'Preparing...' : 'Download retraining CSV'}
              </button>
            </div>
            <p id="retrain-hint" className={styles.hint}>
              Review CSV: every account with its score, label and decision. Retraining CSV: only rows you marked Spam or Genuine; Escalate and unreviewed rows are left out.
            </p>
          </div>
        )}
      </section>

      {/* Queue first: adding a batch comes after the work already waiting. */}
      <UploadPanel features={model.data.features} onUploaded={(id) => { select(id); setFresh(id) }} />

      {selectedId !== undefined && band && (
        <ReviewPanel batchId={selectedId} account={reviewing} band={band} features={model.data.features} onClose={() => setReviewing(null)} />
      )}

      <Dialog.Root open={confirmDelete} onOpenChange={setConfirmDelete}>
        <Dialog.Portal>
          <Dialog.Overlay className={dialog.overlay} />
          <Dialog.Content className={`${dialog.panel} ${styles.dialog}`} onOpenAutoFocus={(e) => { e.preventDefault(); keepBatch.current?.focus() }} onCloseAutoFocus={(e) => {
            // After a delete the delete button is gone: put focus on the queue heading, or on the upload field when no batch is left.
            const target = focusAfterDelete.current
            if (!target) return
            focusAfterDelete.current = null
            e.preventDefault()
            ;(target === 'queue' ? headingRef.current : document.getElementById('csv-file'))?.focus()
          }}>
            <Dialog.Title>Delete this batch?</Dialog.Title>
            <Dialog.Description>
              This removes {item ? `"${batchName(item)}"` : 'the batch'} with its scores and every decision you saved. It cannot be undone. Export first if you still need the results.
            </Dialog.Description>
            {deleteBatch.error && <div className={styles.alert} role="alert">{deleteBatch.error.detail}</div>}
            <div className={styles.exports}>
              <button type="button" onClick={remove} disabled={deleteBatch.isPending}>{deleteBatch.isPending ? 'Deleting...' : 'Delete batch'}</button>
              <Dialog.Close asChild><button type="button" className="secondary" ref={keepBatch}>Keep batch</button></Dialog.Close>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  )
}
