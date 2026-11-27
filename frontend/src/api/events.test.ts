// Tests for streamBatchEvents' error mapping: failures on the events endpoint use the same ApiError rules as other calls.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { streamBatchEvents } from './hooks'

afterEach(() => vi.unstubAllGlobals())

async function failWith(res: Response) {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(res))
  return streamBatchEvents(1, () => {}).then(() => null, (e: unknown) => e)
}

describe('streamBatchEvents errors', () => {
  it('treats an empty-body 502 as the server being unreachable', async () => {
    expect(await failWith(new Response('', { status: 502 }))).toMatchObject({ status: 0 })
  })

  it('keeps the detail of a JSON error', async () => {
    const err = await failWith(new Response(JSON.stringify({ detail: 'Batch not found.' }), { status: 404 }))
    expect(err).toEqual({ status: 404, detail: 'Batch not found.' })
  })

  it('treats a 5xx with a text body as a server error', async () => {
    expect(await failWith(new Response('Internal Server Error', { status: 500 }))).toMatchObject({ status: 500 })
  })
})
