// Pure parser for server-sent-event text, kept apart from fetch so it can be tested on its own.

export interface SseEvent {
  event: string
  data: unknown
}

/**
 * Split buffered stream text into complete events (each ends with a blank line) and the unfinished rest.
 * Throws SyntaxError when a data line is not JSON; the caller turns that into an ApiError.
 */
export function parseSseChunk(buffer: string): { events: SseEvent[]; rest: string } {
  const parts = buffer.split('\n\n')
  const rest = parts.pop() ?? ''
  const events: SseEvent[] = []
  for (const part of parts) {
    const event = /^event: (.*)$/m.exec(part)?.[1]
    const data = /^data: (.*)$/m.exec(part)?.[1]
    if (event && data !== undefined) events.push({ event, data: JSON.parse(data) })
  }
  return { events, rest }
}
