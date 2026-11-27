// Pure input checks for the Check account page; they mirror the server's rules so most mistakes show up before sending.
import type { FeatureMeta } from '../api/types'

export const MAX_TWEETS = 200
export const MAX_TWEET_CHARS = 1000
export const MIN_USEFUL_TWEETS = 10

/** Split pasted text into tweets: blank lines separate them, line breaks inside a tweet stay. */
export function splitTweets(text: string): string[] {
  return text
    .replace(/\r\n?/g, '\n')
    .split(/\n[ \t]*\n/) // a blank (or whitespace-only) line
    .map((t) => t.trim())
    .filter((t) => t.length > 0)
}

export interface TweetCheck {
  tweets: string[]
  errors: string[]
  warnings: string[]
}

/** Errors stop the check; warnings only say the result will be less reliable. */
export function validateTweets(text: string): TweetCheck {
  const tweets = splitTweets(text)
  const errors: string[] = []
  const warnings: string[] = []
  if (tweets.length === 0) errors.push('Paste at least one tweet. Separate tweets with a blank line.')
  if (tweets.length > MAX_TWEETS) errors.push(`Paste at most ${MAX_TWEETS} tweets (you pasted ${tweets.length}).`)
  const long = tweets.filter((t) => t.length > MAX_TWEET_CHARS).length
  if (long > 0) errors.push(`Each tweet can have at most ${MAX_TWEET_CHARS.toLocaleString('en')} characters (${long} too long).`)
  if (tweets.length > 0 && tweets.length < MIN_USEFUL_TWEETS) {
    warnings.push(`Only ${tweets.length} tweet${tweets.length === 1 ? '' : 's'} pasted. Ten or more give a more reliable score.`)
  }
  return { tweets, errors, warnings }
}

/** Check one typed feature value against its metadata; returns a message, or null when it is fine. */
export function validateFeature(meta: FeatureMeta, raw: string): string | null {
  const text = raw.trim()
  if (text === '') return 'Enter a number.'
  const n = Number(text)
  if (!Number.isFinite(n)) return 'Enter a number.'
  if (meta.binary && n !== 0 && n !== 1) return 'Enter 0 (no) or 1 (yes).'
  if (meta.integer && !Number.isInteger(n)) return 'Enter a whole number.'
  const { min, max } = meta.valid_range
  if (min !== null && n < min) return `Enter ${min} or more.`
  if (max !== null && n > max) return `Enter ${max} or less.`
  return null
}

/** Repost ticks are kept by tweet text: a tick survives while that exact tweet is still pasted; others drop. */
export function reconcileReposts(ticked: Set<string>, tweets: string[]): Set<string> {
  const present = new Set(tweets)
  return new Set([...ticked].filter((t) => present.has(t)))
}
