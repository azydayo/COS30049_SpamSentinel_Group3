// Help page (reading sections on the paper, not sheets): plain-language answers about the score, the review band, the model's limits, data retention, the CSV format
// and how a better model goes live. The unseen-community numbers are read from /api/metrics, not typed in.
import { useMetrics, useModel } from '../api/hooks'
import { sourceName } from '../components/charts/SourceDotPlot'
import { ReviewBand } from '../components/ReviewBand'
import { unseenScores } from '../lib/insights'
import styles from '../components/insights/Insights.module.css'

export default function Help() {
  const metrics = useMetrics()
  const band = useModel().data?.review_band
  const unseen = metrics.data ? unseenScores(metrics.data.scores) : []
  return (
    <>
      <h1>Help</h1>
      <p className={styles.lead}>Plain answers about what SpamSentinel shows and what it does not.</p>
      <div className={styles.doc}>
        <section className={styles.section} aria-labelledby="h-score">
          <h2 id="h-score">What the score means</h2>
          <p>The spam score is a score from 0 to 1; higher means more spam-like. Close to 1 means the account looks like the spam accounts the model learned from; close to 0 means it looks like genuine accounts. It is a ranking aid, not a verdict, and it is not a probability that the account is spam in your community.</p>
          <p>The labels Likely spam, Needs review and Likely genuine come from the score and the review band. You make the final decision.</p>
        </section>

        <section className={styles.section} aria-labelledby="h-band">
          <h2 id="h-band">The review band</h2>
          {band && <div className={styles.figure}><ReviewBand band={band} /></div>}
          <p>The review band is the stretch of scores where the model is least sure, drawn the same way on every page. Accounts inside it are labelled Needs review, so a person decides. Scores above the band are Likely spam, and scores below it are Likely genuine.</p>
          <p>You can move the band to fit your own accounts. On the Insights page, upload accounts you have already labelled and save the suggested cutoff. Clear it there to go back to the model&apos;s own band.</p>
          <p>A new cutoff applies to new checks and to batches scored after the change. A batch already scored keeps the band it was scored with, so its labels never change under you; Batch triage shows that band next to the queue.</p>
        </section>

        <section className={styles.section} aria-labelledby="h-new">
          <h2 id="h-new">Why the model is weaker on new communities</h2>
          <p>The model learned from three collections of accounts. When a whole community is new to it, the same model finds spam less reliably. When each community was left out of training and then tested, macro-F1 (a score from 0 to 1, higher is better) was:</p>
          {metrics.isLoading && <p role="status">Loading the scores...</p>}
          {metrics.isError && <div className={styles.alert} role="alert">Could not load the scores. {metrics.error.detail} Reload the page to try again.</div>}
          {unseen.length > 0 && (
            <ul>
              {unseen.map((s) => <li key={s.source}>{sourceName(s.source)}: {s.f1.toFixed(3)}</li>)}
            </ul>
          )}
          <p>Expect more mistakes on accounts from a community unlike those in training, and check more of them by hand.</p>
        </section>

        <section className={styles.section} aria-labelledby="h-tweets">
          <h2 id="h-tweets">Pasted tweets only approximate the training data</h2>
          <p>When you paste an account&apos;s profile and tweets on the Check page, the app works out the features from that text. The training data was built from full account histories, so features from a few pasted tweets are an approximation, and the score can differ from what a full history would give. The page warns you when the input is thin.</p>
        </section>

        <section className={styles.section} aria-labelledby="h-keep">
          <h2 id="h-keep">What the app keeps</h2>
          <p>Batches, with their scores and your decisions, are deleted at the first request after they are 24 hours old, and at server start. Download the review CSV before then if you need it.</p>
          <p>A single check keeps its score, label and reasons. It never keeps the text you pasted.</p>
        </section>

        <section className={styles.section} aria-labelledby="h-csv">
          <h2 id="h-csv">The CSV format</h2>
          <ul>
            <li>One row per account and one column for each of the model&apos;s features, named exactly like the features. The Check page lists them.</li>
            <li>An optional <code>account_ref</code> column keeps your own label for an account. A calibration file also needs a <code>label</code> column: 0 for genuine, 1 for spam.</li>
            <li>UTF-8 text, separated by commas or semicolons, up to 4 MB.</li>
            <li>In a comma-separated file, write numbers without a decimal comma; a comma may only group thousands, as in 1,234. In a semicolon-separated file, a single comma works as a decimal point, as in 0,5.</li>
            <li>Rows with a problem are skipped and listed with the row number and column, and the rest are scored.</li>
          </ul>
        </section>

        <section className={styles.section} aria-labelledby="h-live">
          <h2 id="h-live">How a better model goes live</h2>
          <p>A new model is trained outside the app and added to the model folder with its scores from the promotion check. If it passes, an admin can make it the active version on the Insights page.</p>
          <p>New checks then use that version, and batches you already uploaded keep the scores they have.</p>
        </section>
      </div>
    </>
  )
}
