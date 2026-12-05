// The optional LLM second opinion: its status (polled while the model loads) and a score request.
// Plain component state and Axios rather than React Query: the LLM is an add-on to one check's result, not
// shared page data, and this keeps the Check page rendering in tests that stand in for the query hooks.
import { useCallback, useEffect, useState } from 'react'
import { api, toApiError } from './client'
import type { ApiError, LlmOpinion, LlmStatus, PredictionRequest } from './types'

const POLL_MS = 3000 // while the model is loading onto the GPU (about 30 seconds, once per server start)

/** The server's LLM status; null until the first answer. A failed request reads as unavailable, with the reason. */
export function useLlmStatus(): LlmStatus | null {
  const [status, setStatus] = useState<LlmStatus | null>(null)
  useEffect(() => {
    let alive = true
    let timer: ReturnType<typeof setTimeout> | undefined
    const load = async () => {
      try {
        const next = (await api.get<LlmStatus>('/llm')).data
        if (!alive) return
        setStatus(next)
        if (next.state === 'loading') timer = setTimeout(load, POLL_MS)
      } catch (err) {
        if (alive) setStatus({ state: 'unavailable', available: false, reason: toApiError(err).detail, model: '' })
      }
    }
    void load()
    return () => {
      alive = false
      if (timer) clearTimeout(timer)
    }
  }, [])
  return status
}

/** Ask the LLM about one account; the first request after a server start may wait while the model loads. */
export function useLlmScore() {
  const [data, setData] = useState<LlmOpinion | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [pending, setPending] = useState(false)
  const ask = useCallback(async (body: PredictionRequest) => {
    setPending(true)
    setError(null)
    try {
      setData((await api.post<LlmOpinion>('/llm/score', body)).data)
    } catch (err) {
      setError(toApiError(err))
    } finally {
      setPending(false)
    }
  }, [])
  return { ask, data, error, pending }
}
