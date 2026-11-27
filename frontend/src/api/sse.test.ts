// Tests for parseSseChunk: the pure parser behind the batch progress stream.
import { describe, expect, it } from 'vitest'
import { parseSseChunk } from './sse'

describe('parseSseChunk', () => {
  it('reads two complete events in one chunk', () => {
    const chunk = 'event: progress\ndata: {"scored":100,"total":250}\n\nevent: done\ndata: {"total":250}\n\n'
    const { events, rest } = parseSseChunk(chunk)
    expect(events).toEqual([
      { event: 'progress', data: { scored: 100, total: 250 } },
      { event: 'done', data: { total: 250 } },
    ])
    expect(rest).toBe('')
  })

  it('keeps an event split across two chunks in rest until it is complete', () => {
    const first = parseSseChunk('event: progress\ndata: {"scored":1')
    expect(first.events).toEqual([])
    expect(first.rest).toBe('event: progress\ndata: {"scored":1')
    const second = parseSseChunk(first.rest + ',"total":2}\n\n')
    expect(second.events).toEqual([{ event: 'progress', data: { scored: 1, total: 2 } }])
    expect(second.rest).toBe('')
  })

  it('returns a trailing partial event as rest next to the complete ones', () => {
    const { events, rest } = parseSseChunk('event: progress\ndata: {"scored":1,"total":2}\n\nevent: do')
    expect(events).toHaveLength(1)
    expect(rest).toBe('event: do')
  })

  it('throws on a data line that is not valid JSON', () => {
    expect(() => parseSseChunk('event: progress\ndata: {oops\n\n')).toThrow(SyntaxError)
  })
})
