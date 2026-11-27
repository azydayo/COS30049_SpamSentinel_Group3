// Tests for the pure input checks used on the Check account page.
import { describe, expect, it } from 'vitest'
import type { FeatureMeta } from '../api/types'
import { reconcileReposts, splitTweets, validateFeature, validateTweets } from './validation'

const meta = (over: Partial<FeatureMeta>): FeatureMeta => ({
  name: 'followers_count', category: 'profile', unit: 'accounts', description: 'd',
  integer: false, binary: false, valid_range: { min: 0, max: null },
  typical_range: { p01: 0, p99: 10 }, train_median: 1, ...over,
})

describe('splitTweets', () => {
  it('splits on blank lines and keeps multi-line tweets together', () => {
    expect(splitTweets('one\nstill one\n\ntwo')).toEqual(['one\nstill one', 'two'])
  })
  it('handles Windows line endings and drops empty entries', () => {
    expect(splitTweets('a\r\n\r\nb\r\n\r\n\r\n\r\n  \r\n')).toEqual(['a', 'b'])
  })
})

describe('validateTweets', () => {
  const make = (n: number) => Array.from({ length: n }, (_, i) => `tweet number ${i}`).join('\n\n')
  it('errors at 0 tweets', () => {
    expect(validateTweets('').errors).toHaveLength(1)
  })
  it('errors at 201 tweets but not at 200', () => {
    expect(validateTweets(make(201)).errors).toHaveLength(1)
    expect(validateTweets(make(200)).errors).toHaveLength(0)
  })
  it('errors when a tweet is over 1,000 characters', () => {
    expect(validateTweets('x'.repeat(1001)).errors).toHaveLength(1)
    expect(validateTweets('x'.repeat(1000)).errors).toHaveLength(0)
  })
  it('warns below 10 tweets and not at 10', () => {
    expect(validateTweets(make(9)).warnings).toHaveLength(1)
    expect(validateTweets(make(10)).warnings).toHaveLength(0)
  })
})

describe('validateFeature', () => {
  it('refuses a negative count', () => {
    expect(validateFeature(meta({}), '-1')).not.toBeNull()
  })
  it('refuses 1.2 for a fraction and accepts the boundaries 0 and 1', () => {
    const frac = meta({ name: 'frac_retweets', valid_range: { min: 0, max: 1 } })
    expect(validateFeature(frac, '1.2')).not.toBeNull()
    expect(validateFeature(frac, '0')).toBeNull()
    expect(validateFeature(frac, '1')).toBeNull()
  })
  it('refuses 2.5 for an integer and accepts 2', () => {
    const int = meta({ integer: true })
    expect(validateFeature(int, '2.5')).not.toBeNull()
    expect(validateFeature(int, '2')).toBeNull()
  })
  it('accepts only 0 or 1 for a binary feature', () => {
    const bin = meta({ binary: true, integer: true, valid_range: { min: 0, max: 1 } })
    expect(validateFeature(bin, '2')).not.toBeNull()
    expect(validateFeature(bin, '1')).toBeNull()
  })
  it('refuses text and blanks', () => {
    expect(validateFeature(meta({}), 'abc')).not.toBeNull()
    expect(validateFeature(meta({}), '  ')).not.toBeNull()
  })
  it('accepts the lower boundary of the valid range', () => {
    expect(validateFeature(meta({}), '0')).toBeNull()
  })
})

describe('reconcileReposts', () => {
  it('keeps a tick when the tweet text is unchanged, even if it moved', () => {
    expect([...reconcileReposts(new Set(['b']), ['x', 'b', 'a'])]).toEqual(['b'])
  })
  it('drops ticks for tweets that were removed or edited', () => {
    expect(reconcileReposts(new Set(['a', 'b']), ['a', 'b fixed']).has('b')).toBe(false)
    expect(reconcileReposts(new Set(['a', 'b']), ['a', 'b fixed']).has('a')).toBe(true)
  })
  it('keeps ticks when a tweet is appended', () => {
    expect(reconcileReposts(new Set(['a']), ['a', 'c']).has('a')).toBe(true)
  })
  it('keeps a tick when the tweet is pasted with surrounding whitespace (all callers use the trimmed tweets)', () => {
    const text = '  first tweet  \n\n\t second tweet \n'
    const tweets = validateTweets(text).tweets
    expect(tweets).toEqual(splitTweets(text))
    expect(tweets).toEqual(['first tweet', 'second tweet'])
    const ticked = new Set([tweets[1]])
    expect(reconcileReposts(ticked, validateTweets(text + '\n\nthird').tweets).has('second tweet')).toBe(true)
  })
})
