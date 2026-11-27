// Dashboard, the page after sign-in. Queue first: the five highest-risk accounts still to review and the review progress
// of the latest batch; then its score histogram and decisions donut; then totals by label (batches and single checks). Every figure comes from
// the same queries the other pages use, so a decision saved on Batch triage refreshes this page without a reload.
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useBatch, useBatchHistogram, useBatchProgress, useBatches, useModel, usePredictions } from '../api/hooks'
import type { BatchAccount, Label } from '../api/types'
import { DecisionDonut, type DecisionCounts, type DecisionKey } from '../components/charts/DecisionDonut'
import { ScoreHistogram, type ScoreRange } from '../components/charts/ScoreHistogram'
import { LabelTag, ScoreCell } from '../components/ReviewBand'
import { featureLabel, formatScore, LABEL_TEXT } from '../lib/format'
import styles from './Dashboard.module.css'

const LABELS: Label[] = ['likely_spam', 'needs_review', 'likely_genuine']
const TOP = { reviewed: false, sort: 'score_desc', page_size: 5 } as const
const POLL_MS = 2000
const PARTIAL = 'Still scoring: figures are partial.'
const n = (v: number) => v.toLocaleString('en')

/** The newest batch by upload time (ids rise with time, so they break a tie). */
function newest<T extends { id: number; created: string }>(list: T[] | undefined): T | undefined {
  return list?.reduce<T | undefined>((a, b) => (!a || b.created > a.created || (b.created === a.created && b.id > a.id) ? b : a), undefined)
}

export default function Dashboard() {
  const navigate = useNavigate()
  const model = useModel()
  // While the newest batch is still being scored, ask the (read-only) list every 2 seconds. Asking the batch itself would start scoring.
  const batches = useBatches({ refetchInterval: (d) => (newest(d)?.status === 'done' || !newest(d) ? false : POLL_MS) })
  const checks = usePredictions()

  const list = batches.data ?? []
  const latest = newest(list)
  const latestId = latest?.id
  const finished = latest?.status === 'done'
  // A "pending" batch nobody is scoring yet: open the progress stream once, which starts scoring. A "scoring" one is another
  // tab's work. The start is remembered so the stream is not closed when the list then reports "scoring" (closing it would stop the scoring).
  const [started, setStarted] = useState<number | null>(null)
  useEffect(() => {
    if (latestId !== undefined && latest?.status === 'pending') setStarted(latestId)
  }, [latestId, latest?.status])
  useBatchProgress(latestId, started !== null && started === latestId)
  const top = useBatch(latestId, TOP, { enabled: finished })
  const summary = finished ? top.data?.summary ?? latest : latest
  const histogram = useBatchHistogram(latestId, finished)
  // The latest batch's own band (fixed when it was scored); the user's current band only before scoring starts.
  const band = summary?.review_band ?? model.data?.review_band

  if (batches.isLoading) return <><h1>Dashboard</h1><p role="status">Loading your dashboard...</p></>
  if (batches.isError) return <><h1>Dashboard</h1><div className={styles.alert} role="alert">Could not load your dashboard. {batches.error.detail} Reload the page to try again.</div></>

  const go = (params: Record<string, string>) =>
    navigate({ pathname: '/batch', search: new URLSearchParams({ batch: String(latestId), ...params }).toString() })

  if (!latest || !summary) {
    return (
      <>
        <h1>Dashboard</h1>
        <div className={styles.empty}>
          <p>Upload a batch to see your queue here.</p>
          <p><Link to="/batch">Go to Batch triage</Link></p>
        </div>
        <SingleChecks checks={checks.data} />
      </>
    )
  }

  // The latest batch is counted from its own answer: the list may still show it as not yet scored.
  const inBatches = Object.fromEntries(LABELS.map((l) => [l, list.reduce((sum, b) => sum + (b.id === latest.id ? summary : b).counts[l], 0)])) as Record<Label, number>
  const single = Object.fromEntries(LABELS.map((l) => [l, (checks.data ?? []).filter((c) => c.label === l).length])) as Record<Label, number>
  const counts: DecisionCounts = { ...summary.decisions, unreviewed: Math.max(0, summary.total - summary.reviewed) }
  const name = latest.name ?? `Uploaded batch ${latest.id}`

  return (
    <>
      <h1>Dashboard</h1>
      <p className={styles.lead}>Where your queue stands. Latest batch: {name}, {n(summary.total)} accounts.</p>

      <div className={styles.stack}>
        {/* Queue first: the accounts waiting for a decision, and how far the batch has got. */}
        <div className={styles.first}>
          <section className={`${styles.card} ${styles.wide}`} aria-labelledby="d-risk">
            <h2 id="d-risk">Next to review</h2>
            <p className={styles.muted}>The five accounts in the latest batch with the highest spam score and no decision yet.</p>
            {top.isError ? <div className={styles.alert} role="alert">Could not load the accounts. {top.error.detail} Reload the page to try again.</div>
              : !finished ? <p role="status">This batch is still being scored. Open it in Batch triage to watch progress.</p>
              : !top.data ? <p role="status">Loading accounts...</p>
              : top.data.accounts.length === 0 ? <p>Every account in the latest batch has a decision. Download the review CSV from Batch triage, or upload the next batch.</p>
              : (
                <div className={styles.scroll} tabIndex={0} role="region" aria-label="Next to review">
                  <table className={styles.table}>
                    <caption className="visually-hidden">The five unreviewed accounts with the highest spam score in the latest batch</caption>
                    <thead><tr><th scope="col" className={styles.num}>Row</th><th scope="col">Account</th><th scope="col">Spam score</th><th scope="col">Label</th><th scope="col">Main reason</th><th scope="col"><span className="visually-hidden">Action</span></th></tr></thead>
                    <tbody>
                      {top.data.accounts.map((a: BatchAccount) => (
                        <tr key={a.row}>
                          <td className={styles.num}>{a.row}</td>
                          <td className={styles.account}>{a.account_ref ?? <span className={styles.muted}>none</span>}</td>
                          <td>{band ? <ScoreCell score={a.spam_score} band={band} /> : formatScore(a.spam_score)}</td>
                          <td><LabelTag label={a.label} /></td>
                          <td>{a.top_feature ? featureLabel(a.top_feature) : <span className={styles.muted}>none</span>}</td>
                          <td className={styles.action}>
                            <Link to={`/batch?batch=${latest.id}&row=${a.row}`} state={{ account: a }} aria-label={`Review row ${a.row}${a.account_ref ? `, ${a.account_ref}` : ''}`}>Review</Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
          </section>

          <section className={styles.card} aria-labelledby="d-progress">
            <h2 id="d-progress">Review progress</h2>
            <p className={styles.big}><strong>{n(summary.reviewed)}</strong> of {n(summary.total)} reviewed</p>
            <progress max={summary.total || 1} value={summary.reviewed} aria-label="Accounts reviewed in the latest batch" />
            {!finished && <p role="status">{PARTIAL}</p>}
            <p className={styles.muted}>Model {summary.model_version ?? 'not yet used'}. Expires {new Date(summary.expires_at).toLocaleString('en', { dateStyle: 'medium', timeStyle: 'short' })}.</p>
            <p><Link to={`/batch?batch=${latest.id}`}>Open this batch</Link></p>
          </section>
        </div>

        <div className={styles.grid}>
          <section className={styles.card} aria-labelledby="d-hist">
            <h2 id="d-hist">Scores in the latest batch</h2>
            {!finished ? <p role="status">This batch is still being scored. Open it in Batch triage to watch progress.</p>
              : histogram.isError ? <div className={styles.alert} role="alert">Could not load the chart. {histogram.error.detail} Reload the page to try again.</div>
              : histogram.data && band ? (
                <ScoreHistogram bins={histogram.data.bins} band={band} title=""
                  onSelectRange={(r: ScoreRange) => go({ min: String(r.min), max: String(r.max), ...(r.exclusive ? { exclusive: '1' } : {}) })} />
              ) : <p role="status">Loading the chart...</p>}
          </section>

          <section className={styles.card} aria-labelledby="d-dec">
            <h2 id="d-dec">Decisions in the latest batch</h2>
            {!finished && <p role="status">{PARTIAL}</p>}
            {top.isError ? <div className={styles.alert} role="alert">Could not load the decisions. {top.error.detail} Reload the page to try again.</div>
              : <DecisionDonut counts={counts} onSelect={(k: DecisionKey) => go({ decision: k })} />}
          </section>
        </div>

        <section className={styles.card} aria-labelledby="d-totals">
          <h2 id="d-totals">Totals by label</h2>
          <div className={styles.scroll} tabIndex={0} role="region" aria-label="Totals by label">
            <table className={styles.table}>
              <caption className="visually-hidden">Accounts by label, in uploaded batches and single checks</caption>
              <thead><tr><th scope="col">Label</th><th scope="col" className={styles.num}>In batches</th><th scope="col" className={styles.num}>Single checks</th></tr></thead>
              <tbody>
                {LABELS.map((l) => (
                  <tr key={l}><th scope="row"><LabelTag label={l} /></th><td className={styles.num}>{n(inBatches[l])}</td><td className={styles.num}>{checks.isError ? 'unavailable' : n(single[l])}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
          {!finished && <p role="status">{PARTIAL}</p>}
          <p className={styles.muted}>Batches count every batch you still have. <Link to="/check">Check one account</Link></p>
        </section>
      </div>
    </>
  )
}

/** Single-check counts, shown on their own when there is no batch yet. */
function SingleChecks({ checks }: { checks: { label: Label }[] | undefined }) {
  if (!checks || checks.length === 0) return null
  return (
    <section className={`${styles.card} ${styles.single}`} aria-labelledby="d-single">
      <h2 id="d-single">Single checks</h2>
      <p>{LABELS.map((l) => `${n(checks.filter((c) => c.label === l).length)} ${LABEL_TEXT[l].toLowerCase()}`).join(', ')}.</p>
      <p className={styles.muted}><Link to="/check">Check one account</Link></p>
    </section>
  )
}
