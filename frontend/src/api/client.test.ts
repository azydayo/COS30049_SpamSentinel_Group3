// Tests for toApiError: how server and network failures become one ApiError shape.
import { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { toApiError } from './client'
import { getToken, setToken } from '../auth/token'

/** Build an Axios error carrying a response with the given status and body. */
function responseError(status: number, data: unknown, url = '/predictions'): AxiosError {
  const config = { url } as InternalAxiosRequestConfig
  const response = { status, data, statusText: '', headers: {}, config } as AxiosResponse
  return new AxiosError('failed', 'ERR_BAD_REQUEST', config, {}, response)
}

describe('toApiError', () => {
  beforeEach(() => localStorage.clear())

  it('keeps detail, field and rows from a 422 response', () => {
    const rows = [{ row: 4, field: 'frac_retweets', detail: "Feature 'frac_retweets' must be at most 1.0." }]
    const err = toApiError(responseError(422, { detail: 'No valid rows were found in the file.', field: 'file', rows }))
    expect(err.status).toBe(422)
    expect(err.detail).toBe('No valid rows were found in the file.')
    expect(err.field).toBe('file')
    expect(err.rows).toEqual(rows)
  })

  it('leaves field and rows undefined when the server sends null', () => {
    const err = toApiError(responseError(404, { detail: 'Batch not found.', field: null, rows: null }))
    expect(err.field).toBeUndefined()
    expect(err.rows).toBeUndefined()
  })

  it('maps a network error to status 0 with the unreachable message', () => {
    const err = toApiError(new AxiosError('Network Error', 'ERR_NETWORK'))
    expect(err.status).toBe(0)
    expect(err.detail).toBe("Can't reach the SpamSentinel server. Check that the back end is running.")
  })

  it('maps a 401 to an expired session, clears the token and fires auth:expired', () => {
    setToken('abc')
    const listener = vi.fn()
    window.addEventListener('auth:expired', listener)
    const err = toApiError(responseError(401, { detail: 'Session expired. Please sign in again.', field: null, rows: null }))
    window.removeEventListener('auth:expired', listener)
    expect(err.status).toBe(401)
    expect(err.detail).toBe('Session expired. Please sign in again.')
    expect(getToken()).toBeNull()
    expect(listener).toHaveBeenCalledTimes(1)
  })

  it('does not treat a wrong password at sign-in as an expired session', () => {
    const listener = vi.fn()
    window.addEventListener('auth:expired', listener)
    const err = toApiError(responseError(401, { detail: 'Wrong username or password.', field: null, rows: null }, '/login'))
    window.removeEventListener('auth:expired', listener)
    expect(err.detail).toBe('Wrong username or password.')
    expect(listener).not.toHaveBeenCalled()
  })

  it('treats a proxy 502 with no JSON body as an unreachable back end', () => {
    const err = toApiError(responseError(502, ''))
    expect(err.status).toBe(0)
    expect(err.detail).toBe("Can't reach the SpamSentinel server. Check that the back end is running.")
  })

  it('treats a 500 with an empty or blank body as an unreachable back end', () => {
    expect(toApiError(responseError(500, '')).status).toBe(0)
    expect(toApiError(responseError(500, '  \n  ')).status).toBe(0)
    expect(toApiError(responseError(500, undefined)).detail).toBe(
      "Can't reach the SpamSentinel server. Check that the back end is running.",
    )
  })

  it('keeps a 500 with a text body as a server error', () => {
    const err = toApiError(responseError(500, 'Internal Server Error'))
    expect(err.status).toBe(500)
    expect(err.detail).toBe('Something went wrong on the server. Try again.')
  })

  it('keeps the detail of a 503 the API itself sent', () => {
    const err = toApiError(responseError(503, { detail: 'The sample accounts are not available right now.', field: null, rows: null }))
    expect(err.status).toBe(503)
    expect(err.detail).toBe('The sample accounts are not available right now.')
  })

  it('gives a plain message for an unexpected non-JSON failure', () => {
    const err = toApiError(responseError(500, '<html>oops</html>'))
    expect(err.status).toBe(500)
    expect(err.detail).toBe('Something went wrong on the server. Try again.')
  })
})
