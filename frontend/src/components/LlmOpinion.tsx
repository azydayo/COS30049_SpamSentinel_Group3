// The LLM second-opinion card on Check account: a fine-tuned language model reads the same bio and tweets and
// gives its own score, labelled with the same review band, so a moderator can see whether the two models agree.
// The card says plainly when the LLM cannot run (no GPU, not installed, switched off) or needs tweets to read.
import { useLlmScore, useLlmStatus } from '../api/llm'
import type { Label, PredictionRequest } from '../api/types'
import { formatScore } from '../lib/format'
import { ScoreBar } from './charts/ScoreBar'
import styles from './LlmOpinion.module.css'
import { LabelTag } from './ReviewBand'

export function LlmOpinion({ request, mainLabel }: { request: PredictionRequest | null; mainLabel: Label }) {
  const status = useLlmStatus()
  const { ask, data, error, pending } = useLlmScore()

  if (!request || request.mode !== 'profile') {
    return (
      <Shell>
        <p className={styles.muted}>The LLM reads the bio and tweets, so it gives a second opinion on checks made from a profile and tweets.</p>
      </Shell>
    )
  }
  if (!status) {
    return <Shell><p className={styles.muted} role="status">Checking whether the LLM is available...</p></Shell>
  }
  if (!status.available) {
    return <Shell><p className={styles.muted}>Not available on this server. {status.reason}</p></Shell>
  }
  if (data) {
    const agrees = data.label === mainLabel
    return (
      <Shell>
        <p className={styles.scoreLine}>
          <LabelTag label={data.label} />
          <span className={styles.score}>LLM spam score {formatScore(data.spam_score)}</span>
        </p>
        <ScoreBar score={data.spam_score} band={data.review_band} label={data.label} />
        <p className={agrees ? styles.agree : styles.disagree} role="status">
          {agrees ? 'Agrees with the main model.' : 'Disagrees with the main model: a person should look at this account.'}
        </p>
        <p className={styles.muted}>Read the bio and the first {data.tweets_read} tweets. {data.model}.</p>
      </Shell>
    )
  }
  return (
    <Shell>
      <p className={styles.muted}>
        {status.state === 'loading'
          ? 'The LLM is loading onto the GPU (about 30 seconds, once). You can ask now; the answer waits for it.'
          : 'A fine-tuned language model reads the same bio and tweets and gives its own score.'}
      </p>
      {error && <div className={styles.alert} role="alert">{error.detail}</div>}
      <div>
        <button type="button" onClick={() => void ask(request)} disabled={pending}>
          {pending ? 'The LLM is reading...' : 'Ask the LLM'}
        </button>
      </div>
    </Shell>
  )
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <section className={styles.wrap} aria-labelledby="llm-title">
      <h2 id="llm-title">LLM second opinion</h2>
      {children}
    </section>
  )
}
