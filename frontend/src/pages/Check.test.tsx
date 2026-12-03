import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { FeatureMeta, ModelInfo, PredictionResult, Sample } from '../api/types'

const FEATURE_NAMES = [
  'hashtags_per_tweet_max',
  'hashtags_per_tweet_min',
  'hashtags_per_tweet_mean',
  'hashtags_per_tweet_median',
  'urls_per_tweet_max',
  'urls_per_tweet_min',
  'urls_per_tweet_mean',
  'urls_per_tweet_median',
  'mentions_per_tweet_max',
  'mentions_per_tweet_min',
  'mentions_per_tweet_mean',
  'mentions_per_tweet_median',
  'chars_per_tweet_max',
  'chars_per_tweet_min',
  'chars_per_tweet_mean',
  'chars_per_tweet_median',
  'words_per_tweet_max',
  'words_per_tweet_min',
  'words_per_tweet_mean',
  'words_per_tweet_median',
  'digits_per_tweet_max',
  'digits_per_tweet_min',
  'digits_per_tweet_mean',
  'digits_per_tweet_median',
  'frac_tweets_with_url',
  'frac_tweets_with_hashtag',
  'frac_tweets_with_mention',
  'frac_retweets',
  'frac_tweets_with_spam_word',
  'frac_duplicate_tweets',
  'distinct_mentions_per_tweet',
  'followers_count',
  'followees_count',
  'follower_followee_ratio',
  'statuses_count',
  'has_description',
  'description_length',
  'screen_name_length',
]

const state = vi.hoisted(() => ({
  model: { isLoading: false, isError: false, data: null as ModelInfo | null, error: null as { detail: string } | null },
  samples: { isLoading: false, isError: false, data: [] as Sample[], error: null as { detail: string } | null },
  check: { mutate: vi.fn(), reset: vi.fn(), isPending: false, error: null as { detail: string; field?: string } | null },
}))

vi.mock('../api/hooks', () => ({
  useModel: () => state.model,
  useSamples: () => state.samples,
  useCheck: () => state.check,
}))

vi.mock('../components/charts/ScoreBar', () => ({
  ScoreBar: ({ score }: { score: number }) => <div data-testid="score-chart">Score chart: {score.toFixed(2)}</div>,
}))

vi.mock('../components/charts/Contributions', () => ({
  TOP: 10,
  Contributions: ({ items, showAll }: { items: { feature: string }[]; showAll: boolean }) => (
    <div data-testid="contributions-chart">
      {showAll ? `All ${items.length} reasons` : `Top ${Math.min(10, items.length)} of ${items.length} reasons`}
    </div>
  ),
}))

vi.mock('../components/charts/FeatureVsTypical', () => ({
  FeatureVsTypical: ({ feature, value }: { feature: { name: string }; value: number | null }) => (
    <div data-testid="feature-comparison">{feature.name}: {value ?? 'missing'}</div>
  ),
}))

import Check from './Check'

function makeFeatures(): FeatureMeta[] {
  return FEATURE_NAMES.map((name, index) => {
    const isFraction = name.startsWith('frac_') || name === 'follower_followee_ratio'
    const isBinary = name === 'has_description'
    const isInteger = ['followers_count', 'followees_count', 'statuses_count', 'description_length', 'screen_name_length'].includes(name)
    const category = index < 31 ? 'content' : index < 35 ? 'behaviour' : 'profile'

    return {
      name,
      category,
      unit: '',
      description: name.replace(/_/g, ' '),
      integer: isInteger || isBinary,
      binary: isBinary,
      valid_range: { min: 0, max: isBinary || (isFraction && name !== 'follower_followee_ratio') ? 1 : null },
      typical_range: { p01: 0, p99: 100 },
      train_median: isBinary ? 1 : isFraction ? 0.2 : index + 1,
    }
  })
}

const FEATURES = makeFeatures()
const FEATURE_VALUES = Object.fromEntries(FEATURES.map((feature) => [feature.name, feature.train_median]))
const SAMPLE: Sample = {
  sample_id: 'S01',
  kind: 'confident_spam',
  source: 'cresci',
  true_label: 1,
  features: FEATURE_VALUES,
}

function makeModel(): ModelInfo {
  const reference = Object.fromEntries(FEATURES.map((feature) => [feature.name, {
    spam: { p10: 10, q1: 20, median: 30, q3: 40, p90: 50 },
    genuine: { p10: 1, q1: 2, median: 3, q3: 4, p90: 5 },
  }]))

  return {
    version: 'a2-final',
    model_name: 'LogisticRegression',
    features: FEATURES,
    reference,
    review_band: { low: 0.35, high: 0.65 },
    threshold: 0.5,
    user_cutoff: null,
  }
}

function makePrediction(): PredictionResult {
  const contributions = FEATURES.map((feature, index) => ({
    feature: feature.name,
    value: FEATURE_VALUES[feature.name],
    contribution: index % 2 === 0 ? 0.8 : -0.4,
    toward: index % 2 === 0 ? 'spam' as const : 'genuine' as const,
    note: `Test reason for ${feature.name}.`,
  }))

  return {
    id: 101,
    model_version: 'a2-final',
    spam_score: 0.83,
    label: 'likely_spam',
    needs_review: false,
    review_band: { low: 0.35, high: 0.65 },
    intercept: 0.1,
    contributions,
    features: FEATURE_VALUES,
    warnings: [],
  }
}

function view() {
  return render(<MemoryRouter><Check /></MemoryRouter>)
}

function selectTab(name: string) {
  fireEvent.mouseDown(screen.getByRole('tab', { name }), { button: 0, ctrlKey: false })
}

function returnPredictionOnSuccess() {
  state.check.mutate.mockImplementation((...args: unknown[]) => {
    const options = args[1] as { onSuccess?: (result: PredictionResult) => void }
    options.onSuccess?.(makePrediction())
  })
}

beforeEach(() => {
  state.model = { isLoading: false, isError: false, data: makeModel(), error: null }
  state.samples = { isLoading: false, isError: false, data: [SAMPLE], error: null }
  state.check = { mutate: vi.fn(), reset: vi.fn(), isPending: false, error: null }
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('Check account page', () => {
  it('shows the page, three input tabs and the initial empty result', () => {
    view()

    expect(screen.getByRole('heading', { name: 'Check account' })).toBeTruthy()
    expect(screen.getByRole('tab', { name: 'Sample account' })).toBeTruthy()
    expect(screen.getByRole('tab', { name: 'Profile and tweets' })).toBeTruthy()
    expect(screen.getByRole('tab', { name: 'Features' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'No result yet' })).toBeTruthy()
  })

  it('shows a loading message while the model description is loading', () => {
    state.model = { isLoading: true, isError: false, data: null, error: null }

    view()

    expect(screen.getByRole('status').textContent).toContain('Loading the model description')
  })

  it('shows an error when the model description cannot be loaded', () => {
    state.model = { isLoading: false, isError: true, data: null, error: { detail: 'Model service is unavailable.' } }

    view()

    expect(screen.getByRole('alert').textContent).toContain('Model service is unavailable.')
  })

  it('shows an error when sample accounts cannot be loaded', () => {
    state.samples = { isLoading: false, isError: true, data: [], error: { detail: 'Sample service is unavailable.' } }

    view()

    expect(screen.getByText(/Could not load the samples/)).toBeTruthy()
    expect(screen.getByText(/Sample service is unavailable/)).toBeTruthy()
  })

  it('asks the user to choose a sample before scoring', () => {
    view()
    fireEvent.click(screen.getByRole('button', { name: 'Score this account' }))

    expect(screen.getByText('Choose a sample account.')).toBeTruthy()
    expect(state.check.mutate).not.toHaveBeenCalled()
  })

  it('scores a selected sample and displays its result', () => {
    returnPredictionOnSuccess()
    view()

    fireEvent.change(screen.getByRole('combobox', { name: 'Sample account' }), { target: { value: 'S01' } })
    fireEvent.click(screen.getByRole('button', { name: 'Score this account' }))

    expect(state.check.mutate).toHaveBeenCalledWith(
      { mode: 'features', features: SAMPLE.features },
      expect.objectContaining({ onSuccess: expect.any(Function) }),
    )
    expect(screen.getByText('Spam score 0.83')).toBeTruthy()
    expect(screen.getByText('Likely spam')).toBeTruthy()
    expect(screen.getByText('Known label for this sample: spam.')).toBeTruthy()
    expect(screen.getByText('Review band 0.35 to 0.65: scores inside it need a person to decide.')).toBeTruthy()
  })

  it('shows all reasons and updates the feature comparison when another feature is selected', () => {
    returnPredictionOnSuccess()
    view()

    fireEvent.change(screen.getByRole('combobox', { name: 'Sample account' }), { target: { value: 'S01' } })
    fireEvent.click(screen.getByRole('button', { name: 'Score this account' }))

    expect(screen.getByTestId('contributions-chart').textContent).toBe('Top 10 of 38 reasons')
    const reasonList = screen.getByRole('list', { name: 'Reasons for this score, largest first' })
    expect(within(reasonList).getAllByRole('listitem')).toHaveLength(10)

    fireEvent.click(screen.getByRole('checkbox', { name: 'Show all 38 reasons' }))

    expect(screen.getByTestId('contributions-chart').textContent).toBe('All 38 reasons')
    expect(within(reasonList).getAllByRole('listitem')).toHaveLength(38)

    const comparison = screen.getByLabelText('Compare this feature with typical accounts')
    fireEvent.change(comparison, { target: { value: 'statuses_count' } })
    expect(screen.getByTestId('feature-comparison').textContent).toBe('statuses_count: 35')
  })

  it('switches between input tabs and resets the current API error state', () => {
    view()

    let resetCalls = state.check.reset.mock.calls.length
    selectTab('Profile and tweets')
    expect(screen.getByLabelText('Screen name')).toBeTruthy()
    expect(state.check.reset.mock.calls.length).toBeGreaterThan(resetCalls)

    resetCalls = state.check.reset.mock.calls.length
    selectTab('Features')
    expect(screen.getByRole('button', { name: 'Fill with typical values' })).toBeTruthy()
    expect(state.check.reset.mock.calls.length).toBeGreaterThan(resetCalls)

    resetCalls = state.check.reset.mock.calls.length
    selectTab('Sample account')
    expect(screen.getByRole('combobox', { name: 'Sample account' })).toBeTruthy()
    expect(state.check.reset.mock.calls.length).toBeGreaterThan(resetCalls)
  })

  it('fills the example profile and submits ten tweets', () => {
    returnPredictionOnSuccess()
    view()
    selectTab('Profile and tweets')
    fireEvent.click(screen.getByRole('button', { name: 'Fill with an example' }))

    expect((screen.getByLabelText('Screen name') as HTMLInputElement).value).toBe('cityrunner_amy')
    expect((screen.getByLabelText('Followers') as HTMLInputElement).value).toBe('412')
    expect((screen.getByLabelText('Following') as HTMLInputElement).value).toBe('380')
    expect((screen.getByLabelText('Total posts') as HTMLInputElement).value).toBe('2150')
    expect(screen.getByText('10 tweets found')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Score this account' }))

    const request = state.check.mutate.mock.calls[0][0] as {
      mode: string
      profile: { screen_name: string; followers: number; following: number; posts: number; bio: string }
      tweets: { text: string; repost: boolean }[]
    }
    expect(request.mode).toBe('profile')
    expect(request.profile).toMatchObject({ screen_name: 'cityrunner_amy', followers: 412, following: 380, posts: 2150 })
    expect(request.tweets).toHaveLength(10)
    expect(request.tweets.every((tweet) => tweet.repost === false)).toBe(true)
    expect(screen.getByText('Spam score 0.83')).toBeTruthy()
  })

  it('allows one tweet but shows a warning', () => {
    returnPredictionOnSuccess()
    view()
    selectTab('Profile and tweets')
    fireEvent.click(screen.getByRole('button', { name: 'Fill with an example' }))
    fireEvent.change(screen.getByLabelText('Tweets'), { target: { value: 'Only one tweet for this test.' } })

    expect(screen.getByText('1 tweet found')).toBeTruthy()
    expect(screen.getByText('Only 1 tweet pasted. Ten or more give a more reliable score.')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Score this account' }))

    const request = state.check.mutate.mock.calls[0][0] as { tweets: { text: string; repost: boolean }[] }
    expect(request.tweets).toEqual([{ text: 'Only one tweet for this test.', repost: false }])
    expect(screen.getByText('Spam score 0.83')).toBeTruthy()
  })

  it('shows validation errors when required profile fields and tweets are empty', () => {
    view()
    selectTab('Profile and tweets')
    fireEvent.click(screen.getByRole('button', { name: 'Score this account' }))

    expect(screen.getByText('Enter the screen name.')).toBeTruthy()
    expect(screen.getAllByText('Enter a number.')).toHaveLength(3)
    expect(screen.getByText('Paste at least one tweet. Separate tweets with a blank line.')).toBeTruthy()
    expect(state.check.mutate).not.toHaveBeenCalled()
  })

  it('rejects negative, decimal and non-numeric profile counts', () => {
    view()
    selectTab('Profile and tweets')
    fireEvent.click(screen.getByRole('button', { name: 'Fill with an example' }))

    fireEvent.change(screen.getByLabelText('Followers'), { target: { value: '-1' } })
    fireEvent.change(screen.getByLabelText('Following'), { target: { value: '1.5' } })
    fireEvent.change(screen.getByLabelText('Total posts'), { target: { value: 'abc' } })
    fireEvent.click(screen.getByRole('button', { name: 'Score this account' }))

    expect(screen.getByText('Enter 0 or more.')).toBeTruthy()
    expect(screen.getByText('Enter a whole number.')).toBeTruthy()
    expect(screen.getAllByText('Enter a number.')).toHaveLength(1)
    expect(state.check.mutate).not.toHaveBeenCalled()
  })

  it('fills and submits all 38 model features', () => {
    returnPredictionOnSuccess()
    view()
    selectTab('Features')
    fireEvent.click(screen.getByRole('button', { name: 'Fill with typical values' }))

    expect(screen.getByText('All 38 features are needed.')).toBeTruthy()
    expect((screen.getByLabelText('Followers count') as HTMLInputElement).value).toBe('32')
    expect((screen.getByLabelText('Has description') as HTMLInputElement).value).toBe('1')

    fireEvent.click(screen.getByRole('button', { name: 'Score this account' }))

    const request = state.check.mutate.mock.calls[0][0] as { mode: string; features: Record<string, number> }
    expect(request.mode).toBe('features')
    expect(Object.keys(request.features)).toHaveLength(38)
    expect(request.features.followers_count).toBe(32)
    expect(request.features.has_description).toBe(1)
    expect(screen.getByText('Spam score 0.83')).toBeTruthy()
  })

  it('does not score feature values when a field is invalid', () => {
    view()
    selectTab('Features')
    fireEvent.click(screen.getByRole('button', { name: 'Fill with typical values' }))
    fireEvent.change(screen.getByLabelText('Followers count'), { target: { value: '-1' } })
    fireEvent.click(screen.getByRole('button', { name: 'Score this account' }))

    expect(screen.getByText('Enter 0 or more.')).toBeTruthy()
    expect(state.check.mutate).not.toHaveBeenCalled()
  })

  it('shows a server error above the form when it is not linked to one field', () => {
    state.check.error = { detail: 'Prediction service is unavailable.' }
    view()

    expect(screen.getByRole('alert').textContent).toContain('Prediction service is unavailable.')
  })

  it('disables the score button while a prediction is pending', () => {
    state.check.isPending = true
    view()

    const button = screen.getByRole('button', { name: 'Scoring...' }) as HTMLButtonElement
    expect(button.disabled).toBe(true)
  })
})
