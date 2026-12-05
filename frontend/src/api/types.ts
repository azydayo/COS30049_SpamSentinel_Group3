// Shapes of the API's requests and responses, written from backend/app/schemas.py and routers/*.py.

/** A problem with one CSV row, as listed in `rows` of an error or `rejected_rows` of an upload. */
export interface RowError {
  row: number
  field: string
  detail: string
}

/** The one error shape the client works with (built by toApiError). status 0 means no response. */
export interface ApiError {
  status: number
  detail: string
  field?: string
  rows?: RowError[]
}

export type Label = 'likely_spam' | 'needs_review' | 'likely_genuine'
export type Decision = 'spam' | 'genuine' | 'escalate'

export interface Session {
  token: string
  username: string
  is_admin: boolean
}

export interface Health {
  status: string
  model_loaded: boolean
}

export interface Range {
  min: number | null
  max: number | null
}

export interface FeatureMeta {
  name: string
  category: string
  unit: string
  description: string
  integer: boolean
  binary: boolean
  valid_range: Range
  typical_range: { p01: number; p99: number }
  train_median: number
}

export interface ReviewBand {
  low: number
  high: number
}

/** Per-class spread of one feature in the training data: p10, q1, median, q3, p90 (and mean). */
export type ClassReference = Record<string, number>

export interface ModelInfo {
  version: string
  model_name: string
  features: FeatureMeta[]
  /** feature name -> {spam, genuine} spread; used by the account-vs-typical box plot. */
  reference: Record<string, { spam: ClassReference; genuine: ClassReference }>
  review_band: ReviewBand
  threshold: number
  user_cutoff: number | null
}

/** Scores for one data source: {accuracy, tpr, tnr, f1_macro, roc_auc}. */
export type SourceScores = Record<string, number>

export interface ModelScores {
  heldout?: Record<string, SourceScores>
  lodo?: Record<string, SourceScores>
}

export interface ModelVersion {
  id: string
  file: string
  model_name: string
  created: string
  n_features: number
  status: 'passed' | 'rejected'
  reasons: string[]
  scores: ModelScores
  active: boolean
}

export interface Metrics {
  version: string
  scores: ModelScores
}

export interface Sample {
  sample_id: string
  kind: string
  source: string
  true_label: number | string
  features: Record<string, number | null>
}

export interface Contribution {
  feature: string
  value: number | null
  contribution: number
  toward: 'spam' | 'genuine'
  note: string
}

export interface ProfileInput {
  screen_name: string
  followers: number
  following: number
  posts: number
  bio: string
}

export interface TweetInput {
  text: string
  repost: boolean
}

/** Body of POST /predictions: a profile with tweets, or raw feature values. */
export type PredictionRequest =
  | { mode: 'profile'; profile: ProfileInput; tweets: TweetInput[] }
  | { mode: 'features'; features: Record<string, number | null> }

/** GET /llm: whether the optional LLM second opinion can run on this server, and if not, why. */
export interface LlmStatus {
  state: 'disabled' | 'unavailable' | 'not_loaded' | 'loading' | 'ready' | 'failed'
  available: boolean
  reason: string | null
  model: string
}

/** POST /llm/score: the LLM's own score for the same profile and tweets, labelled with the same band. */
export interface LlmOpinion {
  spam_score: number
  label: Label
  review_band: ReviewBand
  tweets_read: number
  ms: number
  model: string
}

export interface PredictionResult {
  id: number
  model_version: string
  spam_score: number
  label: Label
  needs_review: boolean
  review_band: ReviewBand
  intercept: number
  contributions: Contribution[]
  features: Record<string, number | null>
  warnings: string[]
}

export interface PredictionSummary {
  id: number
  created: string
  model_version: string
  input_mode: 'profile' | 'features'
  spam_score: number
  label: Label
}

export interface ReviewSaved {
  decision: Decision
  notes: string
}

export interface BatchSummary {
  total: number
  scored: number
  counts: Record<Label, number>
  reviewed: number
  /** Accounts per saved decision (they add up to `reviewed`). */
  decisions: Record<Decision, number>
  model_version: string | null
  /** The band this batch was labelled with, fixed when scoring was claimed; null before that (use GET /model's band). */
  review_band: ReviewBand | null
  expires_at: string
  status: string
  rejected_rows: RowError[]
  rejected_total: number
}

export interface BatchListItem extends BatchSummary {
  id: number
  name: string | null
  created: string
}

export interface UploadResult {
  id: number
  status: string
  total: number
  rejected_rows: RowError[]
  rejected_total: number
  expires_at: string
}

export interface BatchAccount {
  row: number
  account_ref: string | null
  spam_score: number
  label: Label
  top_feature: string | null
  review: ReviewSaved | null
}

export interface BatchQuery {
  label?: Label
  min_score?: number
  max_score?: number
  /** True makes max_score a strict bound (histogram bars); the last bar leaves it out. */
  max_exclusive?: boolean
  /** Case-insensitive substring of account_ref. */
  q?: string
  reviewed?: boolean
  /** Only accounts with this saved decision. */
  decision?: Decision
  sort?: 'score_desc' | 'score_asc' | 'row'
  page?: number
  page_size?: number
}

export interface BatchDetail {
  summary: BatchSummary
  accounts: BatchAccount[]
  total_matching: number
}

export interface ReviewSavedRow extends ReviewSaved {
  row: number
}

/** Rates for one edge of the band a saved cutoff gives: genuine accounts flagged (false alarms) and spam caught (TPR). */
export interface EdgeRates {
  threshold: number
  false_alarm_rate: number
  tpr: number
}

export interface CalibrationResult {
  suggested_cutoff: number
  /** At the cutoff itself (score at or above it). */
  false_alarm_rate: number
  tpr: number
  n: number
  meets_target: boolean
  /** The band the suggested cutoff gives once saved (cutoff +/- 0.15, clipped). */
  review_band: ReviewBand
  /** Labelled Likely spam: score above the band's top edge. */
  labelled_spam: EdgeRates
  /** Labelled Likely spam or Needs review: score at or above the band's bottom edge. */
  flagged_or_review: EdgeRates
  /** A label the band makes unreachable, in words. */
  warnings: string[]
  curve: { cutoff: number; false_alarm_rate: number; tpr: number }[]
  rejected_rows: RowError[]
  rejected_total: number
}

export interface SettingsResult {
  cutoff: number | null
  review_band: ReviewBand
}

/** Events sent by GET /batches/{id}/events. */
export type BatchEvent =
  | { event: 'progress'; data: { scored: number; total: number } }
  | { event: 'done'; data: BatchSummary }
  | { event: 'error'; data: { detail: string } }

/** One bar of GET /batches/{id}/histogram: low <= score < high (the last bar also holds 1.0), counts split by label. */
export interface LabelCounts {
  likely_spam: number
  needs_review: number
  likely_genuine: number
}

export interface HistogramBin extends LabelCounts {
  low: number
  high: number
}

export interface BatchHistogram {
  bins: HistogramBin[]
  total: number
}
