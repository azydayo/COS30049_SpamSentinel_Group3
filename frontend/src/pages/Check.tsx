// Check account page: three ways to enter one account (sample, profile with tweets, features) and, on the right,
// the score, its label in words, the review band, warnings and the three charts (score, reasons, comparison).
import * as Tabs from '@radix-ui/react-tabs'
import { useState, type FormEvent } from 'react'
import { useCheck, useModel, useSamples } from '../api/hooks'
import type { ApiError, Contribution, FeatureMeta, ModelInfo, PredictionRequest, PredictionResult, Sample } from '../api/types'
import { Contributions, TOP } from '../components/charts/Contributions'
import { FeatureVsTypical } from '../components/charts/FeatureVsTypical'
import { ScoreBar } from '../components/charts/ScoreBar'
import { LlmOpinion } from '../components/LlmOpinion'
import { LabelTag, ReviewBand } from '../components/ReviewBand'
import { featureLabel, formatScore, formatValue } from '../lib/format'
import { reconcileReposts, validateFeature, validateTweets } from '../lib/validation'
import styles from './Check.module.css'

type Tab = 'sample' | 'profile' | 'features'
type Errors = Record<string, string>

// Example account written for this demo (not taken from any dataset).
const EXAMPLE = {
  screen_name: 'cityrunner_amy',
  followers: '412', following: '380', posts: '2150',
  bio: 'Runner, tea drinker, part-time baker.',
  tweets: [
    'Long run done before breakfast. Legs are jelly but the sunrise was worth it.',
    'Does anyone have a good recipe for sourdough that does not need a full day?',
    'Our local park cleanup is on Saturday at 9. Bring gloves and a friend!',
    'Finished the book club pick. Ending was a surprise, middle was slow.',
    'Rain again. Treadmill day it is.',
    'Tried the new bakery on Elm Street. The cinnamon rolls are dangerous.',
    'Training plan for the autumn half marathon is finally written down.',
    'Anyone else notice how quiet the trails are on weekday mornings?',
    'Thank you all for the kind words after my race last weekend.',
    'Stretching more this month. My calves already say thanks.',
  ].join('\n\n'),
}

const SAMPLE_KIND: Record<string, string> = {
  confident_spam: 'clear spam', confident_genuine: 'clear genuine', uncertain: 'borderline', model_error: 'the model gets this one wrong',
}
const SOURCE_NAME: Record<string, string> = { cresci: 'Cresci', fox8: 'Fox8', honeypot: 'Honeypot' }

/** The dataset's label in words (it may arrive as 0/1 or as text). */
function trueLabelWords(v: number | string): string {
  const t = String(v).toLowerCase()
  return t === '1' || t === 'spam' ? 'spam' : t === '0' || t === 'genuine' ? 'genuine' : t
}

function sampleName(s: Sample): string {
  return `${s.sample_id}: ${SAMPLE_KIND[s.kind] ?? s.kind} (${SOURCE_NAME[s.source] ?? s.source})`
}

/** A whole number of at least 0, as typed; returns a message or null. */
function checkCount(raw: string): string | null {
  const t = raw.trim()
  if (t === '' || !Number.isFinite(Number(t))) return 'Enter a number.'
  if (!Number.isInteger(Number(t))) return 'Enter a whole number.'
  if (Number(t) < 0) return 'Enter 0 or more.'
  return null
}

/** Label with the field's error text and the ids that link them for screen readers. */
function Field({ id, label, hint, error, children }: { id: string; label: string; hint?: string; error?: string | null; children: React.ReactNode }) {
  return (
    <div className={styles.field}>
      <label htmlFor={id}>{label}</label>
      {hint && <p className={styles.hint} id={`${id}-hint`}>{hint}</p>}
      {children}
      {error && <p className="field-error" id={`${id}-error`}>{error}</p>}
    </div>
  )
}
const describedBy = (id: string, hint: boolean, error: boolean) =>
  [hint ? `${id}-hint` : '', error ? `${id}-error` : ''].filter(Boolean).join(' ') || undefined

export default function Check() {
  const model = useModel()
  const samples = useSamples()
  const check = useCheck()

  const [tab, setTab] = useState<Tab>('sample')
  const [sampleId, setSampleId] = useState('')
  const [profile, setProfile] = useState({ screen_name: '', followers: '', following: '', posts: '', bio: '' })
  const [tweetText, setTweetText] = useState('')
  const [reposts, setReposts] = useState<Set<string>>(new Set())
  const [values, setValues] = useState<Record<string, string>>({})
  const [errors, setErrors] = useState<Errors>({})
  // `request` is kept for the LLM second opinion, which reads the same profile and tweets (profile mode only).
  const [shown, setShown] = useState<{ result: PredictionResult; sample: Sample | null; request: PredictionRequest | null } | null>(null)
  const [showAll, setShowAll] = useState(false)
  const [picked, setPicked] = useState<{ id: number; feature: string } | null>(null)

  const features = model.data?.features ?? []
  const tweets = validateTweets(tweetText)
  const apiError: ApiError | null = check.error

  // Ids of the inputs on the open tab: a server error naming one of them shows beside it, any other shows at the top.
  const fieldIds = tab === 'profile' ? ['screen_name', 'followers', 'following', 'posts', 'bio', 'tweets'] : tab === 'features' ? features.map((f) => f.name) : []
  const serverField = apiError?.field && fieldIds.includes(apiError.field) ? apiError.field : null
  const errorFor = (name: string) => errors[name] ?? (serverField === name ? apiError?.detail : null) ?? null
  const pageError = apiError && !serverField ? apiError.detail : null

  function submit(body: Parameters<typeof check.mutate>[0], sample: Sample | null) {
    check.mutate(body, {
      onSuccess: (result) => { setShown({ result, sample, request: body.mode === 'profile' ? body : null }); setShowAll(false) },
    })
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    setErrors({})
    check.reset()
    if (tab === 'sample') {
      const sample = samples.data?.find((s) => s.sample_id === sampleId)
      if (!sample) return setErrors({ sample: 'Choose a sample account.' })
      return submit({ mode: 'features', features: sample.features }, sample)
    }
    if (tab === 'profile') {
      const found: Errors = {}
      if (!profile.screen_name.trim()) found.screen_name = 'Enter the screen name.'
      else if (profile.screen_name.trim().length > 50) found.screen_name = 'Use 50 characters or fewer.'
      for (const k of ['followers', 'following', 'posts'] as const) {
        const msg = checkCount(profile[k])
        if (msg) found[k] = msg
      }
      if (profile.bio.length > 160) found.bio = 'Use 160 characters or fewer.'
      if (tweets.errors.length) found.tweets = tweets.errors[0]
      if (Object.keys(found).length) return setErrors(found)
      return submit({
        mode: 'profile',
        profile: { screen_name: profile.screen_name.trim(), followers: Number(profile.followers), following: Number(profile.following), posts: Number(profile.posts), bio: profile.bio },
        tweets: tweets.tweets.map((text) => ({ text, repost: reposts.has(text) })),
      }, null)
    }
    const found: Errors = {}
    for (const f of features) {
      const msg = validateFeature(f, values[f.name] ?? '')
      if (msg) found[f.name] = msg
    }
    if (Object.keys(found).length) return setErrors(found)
    submit({ mode: 'features', features: Object.fromEntries(features.map((f) => [f.name, Number(values[f.name])])) }, null)
  }

  if (model.isLoading) return <p role="status">Loading the model description...</p>
  if (model.isError || !model.data) {
    return <div className={styles.alert} role="alert">{model.error?.detail ?? 'Could not load the model.'} Reload the page to try again.</div>
  }

  return (
    <>
      <h1>Check account</h1>
      <p className={styles.lead}>Score one account and see why. Pick a sample, paste an account&apos;s details, or enter the model&apos;s features.</p>
      <div className={styles.layout}>
        <form className={styles.card} onSubmit={onSubmit} noValidate>
          <Tabs.Root value={tab} onValueChange={(v) => { setTab(v as Tab); setErrors({}); check.reset() }}>
            <Tabs.List className={styles.tabs} aria-label="How to enter the account">
              <Tabs.Trigger className={styles.tab} value="sample">Sample account</Tabs.Trigger>
              <Tabs.Trigger className={styles.tab} value="profile">Profile and tweets</Tabs.Trigger>
              <Tabs.Trigger className={styles.tab} value="features">Features</Tabs.Trigger>
            </Tabs.List>

            <Tabs.Content value="sample" className={styles.panel}>
              <Field id="sample" label="Sample account" hint="Accounts from the research data, with features only (no text)." error={errors.sample}>
                {samples.isError ? (
                  <p className="field-error">Could not load the samples. {samples.error?.detail}</p>
                ) : (
                  <select id="sample" value={sampleId} onChange={(e) => { setSampleId(e.target.value); setErrors({}) }} aria-invalid={!!errors.sample}
                    aria-describedby={describedBy('sample', true, !!errors.sample)}>
                    <option value="">Choose a sample</option>
                    {samples.data?.map((s) => <option key={s.sample_id} value={s.sample_id}>{sampleName(s)}</option>)}
                  </select>
                )}
              </Field>
            </Tabs.Content>

            <Tabs.Content value="profile" className={styles.panel}>
              <p className={styles.note}>Pasted text only approximates the data the model learned from. A features file is the closest match.</p>
              <button type="button" className="secondary" onClick={() => { setProfile({ screen_name: EXAMPLE.screen_name, followers: EXAMPLE.followers, following: EXAMPLE.following, posts: EXAMPLE.posts, bio: EXAMPLE.bio }); setTweetText(EXAMPLE.tweets); setReposts(new Set()) }}>
                Fill with an example
              </button>
              <Field id="screen_name" label="Screen name" hint="Only its length is used. It is not stored." error={errorFor('screen_name')}>
                <input id="screen_name" value={profile.screen_name} maxLength={50} onChange={(e) => setProfile({ ...profile, screen_name: e.target.value })}
                  aria-invalid={!!errorFor('screen_name')} aria-describedby={describedBy('screen_name', true, !!errorFor('screen_name'))} />
              </Field>
              <div className={styles.row3}>
                {([['followers', 'Followers'], ['following', 'Following'], ['posts', 'Total posts']] as const).map(([k, label]) => (
                  <Field key={k} id={k} label={label} error={errorFor(k)}>
                    <input id={k} inputMode="numeric" value={profile[k]} onChange={(e) => setProfile({ ...profile, [k]: e.target.value })}
                      aria-invalid={!!errorFor(k)} aria-describedby={describedBy(k, false, !!errorFor(k))} />
                  </Field>
                ))}
              </div>
              <Field id="bio" label="Bio" hint="Up to 160 characters. Leave empty if there is none." error={errorFor('bio')}>
                <textarea id="bio" rows={2} value={profile.bio} onChange={(e) => setProfile({ ...profile, bio: e.target.value })}
                  aria-invalid={!!errorFor('bio')} aria-describedby={describedBy('bio', true, !!errorFor('bio'))} />
              </Field>
              <Field id="tweets" label="Tweets" hint="Paste 1 to 200 tweets. Separate tweets with a blank line; a tweet can have line breaks." error={errorFor('tweets')}>
                <textarea id="tweets" rows={8} value={tweetText} onChange={(e) => { setTweetText(e.target.value); setReposts(reconcileReposts(reposts, validateTweets(e.target.value).tweets)) }}
                  aria-invalid={!!errorFor('tweets')} aria-describedby={describedBy('tweets', true, !!errorFor('tweets'))} />
              </Field>
              <p className={styles.count} aria-live="polite">{tweets.tweets.length} tweet{tweets.tweets.length === 1 ? '' : 's'} found</p>
              {tweets.warnings.map((w) => <p key={w} className={styles.warn}>{w}</p>)}
              {new Set(tweets.tweets).size < tweets.tweets.length && <p className={styles.hint}>Identical tweets share one repost tick.</p>}
              {tweets.tweets.length > 0 && (
                <ul className={styles.tweetList} aria-label="Tweets found">
                  {tweets.tweets.slice(0, 200).map((t, i) => (
                    <li key={i}>
                      <span className={styles.tweetText}>{t.length > 90 ? `${t.slice(0, 90)}...` : t}</span>
                      <label className={styles.inline}>
                        <input type="checkbox" checked={reposts.has(t)} onChange={(e) => {
                          const next = new Set(reposts)
                          if (e.target.checked) next.add(t); else next.delete(t)
                          setReposts(next)
                        }} />
                        This is a repost
                      </label>
                    </li>
                  ))}
                </ul>
              )}
            </Tabs.Content>

            <Tabs.Content value="features" className={styles.panel}>
              <div className={styles.rowActions}>
                <button type="button" className="secondary" onClick={() => setValues(Object.fromEntries(features.map((f) => [f.name, String(f.train_median)])))}>
                  Fill with typical values
                </button>
                <span className={styles.hint}>All {features.length} features are needed.</span>
              </div>
              <FeatureFields features={features} values={values} setValues={setValues} errorFor={errorFor} />
            </Tabs.Content>
          </Tabs.Root>

          {pageError && <div className={styles.alert} role="alert">{pageError}</div>}
          <button type="submit" disabled={check.isPending}>{check.isPending ? 'Scoring...' : 'Score this account'}</button>
        </form>

        <section className={styles.results} aria-label="Result">
          {shown ? (
            <Result result={shown.result} sample={shown.sample} request={shown.request} model={model.data} showAll={showAll}
              setShowAll={setShowAll} picked={picked} setPicked={setPicked} />
          ) : (
            <div className={styles.empty}>
              <h2>No result yet</h2>
              <p>Pick a sample or enter an account in the form, then choose Score this account. The score, the reasons and how the account compares with typical ones appear here.</p>
            </div>
          )}
        </section>
      </div>
    </>
  )
}

/** One input per feature, grouped by category, with unit, description and typical range as hints. */
function FeatureFields({ features, values, setValues, errorFor }: {
  features: FeatureMeta[]
  values: Record<string, string>
  setValues: (v: Record<string, string>) => void
  errorFor: (name: string) => string | null
}) {
  const groups = [...new Set(features.map((f) => f.category))]
  return (
    <>
      {groups.map((cat) => (
        <fieldset key={cat} className={styles.group}>
          <legend>{cat.charAt(0).toUpperCase() + cat.slice(1)}</legend>
          {features.filter((f) => f.category === cat).map((f) => {
            const err = errorFor(f.name)
            const hint = `${f.description}${f.unit ? ` (${f.unit})` : ''}. Typical ${formatValue(f.typical_range.p01)} to ${formatValue(f.typical_range.p99)}.`
            return (
              <Field key={f.name} id={f.name} label={featureLabel(f.name)} hint={hint} error={err}>
                <input id={f.name} inputMode="decimal" value={values[f.name] ?? ''} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}
                  aria-invalid={!!err} aria-describedby={describedBy(f.name, true, !!err)} />
              </Field>
            )
          })}
        </fieldset>
      ))}
    </>
  )
}

/** Text version of the reasons chart: reachable by keyboard and screen reader, not hover-only. */
function ReasonList({ items, features }: { items: Contribution[]; features: FeatureMeta[] }) {
  return (
    <ol className={styles.reasons} aria-label="Reasons for this score, largest first">
      {items.map((c) => (
        <li key={c.feature}>
          <strong>{featureLabel(c.feature)}</strong> ({features.find((f) => f.name === c.feature)?.description ?? c.feature}): pushes{' '}
          {c.toward === 'spam' ? 'toward spam' : 'toward genuine'}. {c.note}
        </li>
      ))}
    </ol>
  )
}

/** The right-hand side: score, label, band, warnings, the LLM second opinion and the three charts. */
function Result({ result, sample, request, model, showAll, setShowAll, picked, setPicked }: {
  result: PredictionResult
  sample: Sample | null
  request: PredictionRequest | null
  model: ModelInfo
  showAll: boolean
  setShowAll: (v: boolean) => void
  picked: { id: number; feature: string } | null
  setPicked: (v: { id: number; feature: string }) => void
}) {
  const top = result.contributions[0]?.feature ?? model.features[0]?.name
  const featureName = picked?.id === result.id ? picked.feature : top
  const meta = model.features.find((f) => f.name === featureName)
  const ref = featureName ? model.reference?.[featureName] : undefined
  return (
    <>
      <div className={styles.card}>
        <p className={styles.scoreLine} aria-live="polite">
          <LabelTag label={result.label} large />
          <span className={styles.score}>Spam score {formatScore(result.spam_score)}</span>
        </p>
        <ReviewBand band={result.review_band} score={result.spam_score} />
        {sample && <p className={styles.hint}>Known label for this sample: {trueLabelWords(sample.true_label)}.</p>}
        {result.warnings.map((w) => <p key={w} className={styles.warn} role="status">{w}</p>)}
      </div>
      <div className={styles.card}><ScoreBar score={result.spam_score} band={result.review_band} label={result.label} /></div>
      {/* Keyed by the check, so a new result starts with no LLM answer from the last one. */}
      <div className={styles.card}><LlmOpinion key={result.id} request={request} mainLabel={result.label} /></div>
      <div className={styles.card}>
        <h2>Why this score</h2>
        <Contributions items={result.contributions} showAll={showAll} />
        {result.contributions.length > 10 && (
          <label className={styles.inline}>
            <input type="checkbox" checked={showAll} onChange={(e) => setShowAll(e.target.checked)} />
            Show all {result.contributions.length} reasons
          </label>
        )}
        <ReasonList items={showAll ? result.contributions : result.contributions.slice(0, TOP)} features={model.features} />
      </div>
      {meta && (
        <div className={styles.card}>
          <label htmlFor="compare-feature">Compare this feature with typical accounts</label>
          <select id="compare-feature" value={meta.name} onChange={(e) => setPicked({ id: result.id, feature: e.target.value })}>
            {model.features.map((f) => <option key={f.name} value={f.name}>{featureLabel(f.name)}</option>)}
          </select>
          <FeatureVsTypical feature={meta} value={result.features[meta.name] ?? null}
            reference={ref} />
        </div>
      )}
    </>
  )
}
