// React Query hooks for every endpoint. Mutations invalidate the queries they change, so pages refetch by themselves.
import { AxiosError, type AxiosResponse } from 'axios'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api, toApiError } from './client'
import { parseSseChunk } from './sse'
import { getToken } from '../auth/token'
import type {
  ApiError, BatchDetail, BatchHistogram, BatchEvent, BatchListItem, BatchQuery, CalibrationResult, Decision, Health, Metrics,
  ModelInfo, ModelVersion, PredictionRequest, PredictionResult, PredictionSummary, ReviewSavedRow, Sample,
  SettingsResult, Session, UploadResult,
} from './types'

/** Credentials for sign-in and register. */
export interface Credentials {
  username: string
  password: string
}

export async function login(c: Credentials): Promise<Session> {
  return (await api.post<Session>('/login', c)).data
}

export async function register(c: Credentials): Promise<Session> {
  return (await api.post<Session>('/register', c)).data
}

/** Polls the health endpoint; an error with status 0 means the back end is down. */
export function useHealth() {
  return useQuery<Health, ApiError>({
    queryKey: ['health'],
    queryFn: async () => (await api.get<Health>('/health')).data,
    refetchInterval: 15_000,
    retry: false,
  })
}

export function useModel() {
  return useQuery<ModelInfo, ApiError>({
    queryKey: ['model'],
    queryFn: async () => (await api.get<ModelInfo>('/model')).data,
  })
}

export function useModels() {
  return useQuery<ModelVersion[], ApiError>({
    queryKey: ['models'],
    queryFn: async () => (await api.get<ModelVersion[]>('/models')).data,
  })
}

/** Admin only: make a passed version active. Everything that depends on the model refetches. After a failed switch the
 * versions list is fetched again, since the failure may mean it is out of date (for example another admin switched). */
export function useSwitchModel() {
  const qc = useQueryClient()
  return useMutation<{ active: string }, ApiError, string>({
    mutationFn: async (version) => (await api.put<{ active: string }>('/models/active', { version })).data,
    onSuccess: () => {
      for (const key of ['model', 'models', 'metrics', 'samples']) qc.invalidateQueries({ queryKey: [key] })
    },
    onError: () => {
      qc.invalidateQueries({ queryKey: ['models'] })
    },
  })
}

export function useSamples() {
  return useQuery<Sample[], ApiError>({
    queryKey: ['samples'],
    queryFn: async () => (await api.get<Sample[]>('/samples')).data,
  })
}

export function usePredictions(label?: string) {
  return useQuery<PredictionSummary[], ApiError>({
    queryKey: ['predictions', label ?? 'all'],
    queryFn: async () => (await api.get<PredictionSummary[]>('/predictions', { params: { label } })).data,
  })
}

/** Score one account (POST /predictions) and refresh the history. */
export function useCheck() {
  const qc = useQueryClient()
  return useMutation<PredictionResult, ApiError, PredictionRequest>({
    mutationFn: async (body) => (await api.post<PredictionResult>('/predictions', body)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['predictions'] }),
  })
}

export function useDeletePrediction() {
  const qc = useQueryClient()
  return useMutation<void, ApiError, number>({
    mutationFn: async (id) => {
      await api.delete(`/predictions/${id}`)
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['predictions'] }),
  })
}

/** The batch list; refetchInterval (given the data) lets a page poll while a batch is still being scored. */
export function useBatches(options: { refetchInterval?: (data: BatchListItem[] | undefined) => number | false } = {}) {
  return useQuery<BatchListItem[], ApiError>({
    queryKey: ['batches'],
    refetchInterval: options.refetchInterval ? (q) => options.refetchInterval!(q.state.data) : undefined,
    queryFn: async () => (await api.get<BatchListItem[]>('/batches')).data,
  })
}

/** One page of a batch's accounts; the query params are part of the key so each filter caches separately. */
export function useBatch(id: number | undefined, query: BatchQuery = {}, options: { refetchInterval?: number | false | ((data: BatchDetail | undefined) => number | false); keepPrevious?: boolean; enabled?: boolean } = {}) {
  return useQuery<BatchDetail, ApiError>({
    queryKey: ['batch', id, query],
    queryFn: async () => (await api.get<BatchDetail>(`/batches/${id}`, { params: query })).data,
    enabled: id !== undefined && options.enabled !== false,
    refetchInterval: typeof options.refetchInterval === 'function' ? (q) => (options.refetchInterval as (d: BatchDetail | undefined) => number | false)(q.state.data) : options.refetchInterval,
    // Keep the old page on screen while a new filter loads, but never show another batch's rows.
    placeholderData: options.keepPrevious ? (prev, prevQuery) => (prevQuery?.queryKey[1] === id ? prev : undefined) : undefined,
  })
}

/** Upload a CSV as the multipart field "file". */
export function useUploadBatch() {
  const qc = useQueryClient()
  return useMutation<UploadResult, ApiError, File>({
    mutationFn: async (file) => {
      const form = new FormData()
      form.append('file', file)
      return (await api.post<UploadResult>('/batches', form)).data
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['batches'] }),
  })
}

export function useDeleteBatch() {
  const qc = useQueryClient()
  return useMutation<void, ApiError, number>({
    mutationFn: async (id) => {
      await api.delete(`/batches/${id}`)
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['batches'] }),
  })
}

export interface ReviewVars {
  batchId: number
  row: number
  decision: Decision
  notes: string
}

/** Save a moderator's decision; refreshes that batch and the batch list (reviewed counts). */
export function useReview() {
  const qc = useQueryClient()
  return useMutation<ReviewSavedRow, ApiError, ReviewVars>({
    mutationFn: async ({ batchId, row, decision, notes }) =>
      (await api.put<ReviewSavedRow>(`/batches/${batchId}/accounts/${row}/review`, { decision, notes })).data,
    onSuccess: (_data, v) => {
      qc.invalidateQueries({ queryKey: ['batch', v.batchId] })
      qc.invalidateQueries({ queryKey: ['batches'] })
    },
  })
}

/** Upload a labelled CSV and get a suggested cutoff back. Nothing is saved, so nothing is invalidated. */
export function useCalibration() {
  return useMutation<CalibrationResult, ApiError, File>({
    mutationFn: async (file) => {
      const form = new FormData()
      form.append('file', file)
      return (await api.post<CalibrationResult>('/calibration', form)).data
    },
  })
}

/** Save (or clear with null) the user's cutoff. It applies to new checks and to batches scored after the change;
 * a batch already scored keeps the band it was scored with (summary.review_band). */
export function useSettings() {
  const qc = useQueryClient()
  return useMutation<SettingsResult, ApiError, number | null>({
    mutationFn: async (cutoff) => (await api.put<SettingsResult>('/settings', { cutoff })).data,
    onSuccess: () => {
      // The user's band changes (GET /model), and a batch not yet scored will now be scored with it.
      for (const key of ['model', 'batch', 'batches', 'predictions']) qc.invalidateQueries({ queryKey: [key] })
    },
  })
}

export function useMetrics() {
  return useQuery<Metrics, ApiError>({
    queryKey: ['metrics'],
    queryFn: async () => (await api.get<Metrics>('/metrics')).data,
  })
}

/** Fetch a batch export as a Blob (review or retraining CSV) for the page to save. */
export async function exportBatch(id: number, format: 'review' | 'retraining'): Promise<Blob> {
  return (await api.get<Blob>(`/batches/${id}/export`, { params: { format }, responseType: 'blob' })).data
}

/**
 * Read a batch's server-sent events (progress, done, error). EventSource cannot send the Authorization header,
 * so this reads the stream with fetch. Resolves when the stream ends; abort through the signal.
 */
export async function streamBatchEvents(id: number, onEvent: (e: BatchEvent) => void, signal?: AbortSignal): Promise<void> {
  const base = import.meta.env.VITE_API_URL ?? '/api'
  const token = getToken()
  let res: Response
  try {
    res = await fetch(`${base}/batches/${id}/events`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      signal,
    })
  } catch (err) {
    if (signal?.aborted) throw err // the caller stopped the stream on purpose
    throw toApiError(err)
  }
  if (!res.ok || !res.body) {
    // Same mapping as every other request (401 clears the token, an empty-body 5xx means unreachable).
    const text = await res.text().catch(() => '')
    let data: unknown = text
    try { data = JSON.parse(text) } catch { /* not JSON: keep the raw text */ }
    const response = { status: res.status, data, statusText: res.statusText, headers: {}, config: {} } as AxiosResponse
    throw toApiError(new AxiosError('Request failed', undefined, undefined, undefined, response))
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) return
      const { events, rest } = parseSseChunk(buffer + value)
      buffer = rest
      for (const e of events) onEvent(e as BatchEvent)
    }
  } catch (err) {
    if (signal?.aborted) throw err
    throw toApiError(err)
  }
}

export type ProgressPhase = 'idle' | 'streaming' | 'done' | 'fallback'

export interface BatchProgress {
  phase: ProgressPhase
  scored: number
  total: number
  /** Why the live stream was given up (shown as a short note); null otherwise. */
  message: string | null
}

/**
 * Live scoring progress for one batch. While `active`, it reads the events stream (progress, done, error). If the stream
 * fails or ends early the phase becomes 'fallback': the caller then refetches the batch every 2 seconds instead.
 * On the done event the batch queries are refetched.
 */
export function useBatchProgress(id: number | undefined, active: boolean): BatchProgress {
  const qc = useQueryClient()
  const [state, setState] = useState<BatchProgress & { id?: number }>({ phase: 'idle', scored: 0, total: 0, message: null })
  useEffect(() => {
    if (id === undefined || !active) return
    const ctrl = new AbortController()
    let finished = false
    const giveUp = (message: string) => {
      finished = true
      setState((s) => ({ ...s, phase: 'fallback', message }))
    }
    setState({ id, phase: 'streaming', scored: 0, total: 0, message: null })
    streamBatchEvents(id, (e) => {
      if (e.event === 'progress') setState((s) => ({ ...s, scored: e.data.scored, total: e.data.total }))
      else if (e.event === 'done') {
        finished = true
        setState((s) => ({ ...s, phase: 'done', scored: e.data.scored, total: e.data.total }))
        for (const key of ['batches', 'batch', 'batchHistogram']) qc.invalidateQueries({ queryKey: key === 'batches' ? [key] : [key, id] })
      } else giveUp(e.data.detail)
    }, ctrl.signal).then(
      () => { if (!finished && !ctrl.signal.aborted) giveUp('The live progress stream ended early.') },
      (err: unknown) => { if (!ctrl.signal.aborted) giveUp((err as ApiError).detail ?? 'The live progress stream stopped.') },
    )
    return () => ctrl.abort()
  }, [id, active, qc])
  if (state.id !== id) return { phase: active ? 'streaming' : 'idle', scored: 0, total: 0, message: null }
  return state
}

/** Score counts per bar for the whole batch, computed on the server (one request, no paging). It counts scored rows
 * only, so a page can poll it (refetchMs) while the batch is being scored. */
export function useBatchHistogram(id: number | undefined, enabled: boolean, bins = 20, refetchMs: number | false = false) {
  return useQuery<BatchHistogram, ApiError>({
    queryKey: ['batchHistogram', id, bins],
    enabled: enabled && id !== undefined,
    refetchInterval: refetchMs,
    queryFn: async () => (await api.get<BatchHistogram>(`/batches/${id}/histogram`, { params: { bins } })).data,
  })
}
