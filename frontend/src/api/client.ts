// The one Axios instance: adds the token to every request and turns every failure into an ApiError.
import axios, { isAxiosError } from 'axios'
import { clearToken, getToken } from '../auth/token'
import type { ApiError } from './types'

export const NETWORK_MESSAGE = "Can't reach the SpamSentinel server. Check that the back end is running."
const SERVER_MESSAGE = 'Something went wrong on the server. Try again.'
const EXPIRED_MESSAGE = 'Session expired. Please sign in again.'

export const api = axios.create({ baseURL: import.meta.env.VITE_API_URL ?? '/api' })

api.interceptors.request.use((config) => {
  const token = getToken()
  if (token) config.headers.set('Authorization', `Bearer ${token}`)
  return config
})

// Every failed request rejects with an ApiError, so callers never see raw Axios errors.
api.interceptors.response.use(
  (response) => response,
  (error: unknown) => Promise.reject(toApiError(error)),
)

/** True for the sign-in calls, where a 401 means a wrong password, not an expired session. */
function isCredentialCall(url: string | undefined): boolean {
  return url === '/login' || url === '/register'
}

/** Turn anything thrown by a request into the shared ApiError. A 401 also clears the token and fires `auth:expired`. */
export function toApiError(err: unknown): ApiError {
  if (!isAxiosError(err)) {
    // fetch() rejects with a TypeError when it cannot connect; a bad SSE line gives a SyntaxError.
    if (err instanceof TypeError) return { status: 0, detail: NETWORK_MESSAGE }
    if (err instanceof SyntaxError) return { status: 0, detail: 'Scoring progress could not be read. Reload the page to continue.' }
    return { status: 0, detail: err instanceof Error ? err.message : SERVER_MESSAGE }
  }
  const response = err.response
  if (!response) return { status: 0, detail: NETWORK_MESSAGE }

  const body = response.data as { detail?: unknown; field?: unknown; rows?: unknown } | null
  const hasDetail = typeof body === 'object' && body !== null && typeof body.detail === 'string'
  // A dev proxy or gateway answers a refused connection with a 5xx and an empty body: same as no response.
  // A 5xx with text in the body (for example "Internal Server Error") is a real server error.
  const raw: unknown = response.data
  const emptyBody = raw == null || (typeof raw === 'string' && raw.trim() === '')
  if (!hasDetail && response.status >= 500 && emptyBody) return { status: 0, detail: NETWORK_MESSAGE }
  const apiError: ApiError = {
    status: response.status,
    detail: hasDetail ? (body!.detail as string) : SERVER_MESSAGE,
  }
  if (hasDetail && typeof body!.field === 'string') apiError.field = body!.field
  if (hasDetail && Array.isArray(body!.rows)) apiError.rows = body!.rows
  if (response.status === 401 && !isCredentialCall(err.config?.url)) {
    if (!hasDetail) apiError.detail = EXPIRED_MESSAGE
    clearToken()
    window.dispatchEvent(new Event('auth:expired'))
  }
  return apiError
}
