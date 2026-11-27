// Regression test for the model switch (R17): after a failed switch the versions list is fetched again, since the
// failure may mean the list is out of date. The HTTP client is a stand-in.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, renderHook, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { describe, expect, it, vi } from 'vitest'

const put = vi.hoisted(() => vi.fn())
vi.mock('./client', () => ({ api: { put, get: vi.fn(), post: vi.fn(), delete: vi.fn() } }))

import { useSwitchModel } from './hooks'

function setup() {
  const qc = new QueryClient({ defaultOptions: { mutations: { retry: false } } })
  const invalidate = vi.spyOn(qc, 'invalidateQueries')
  const wrapper = ({ children }: { children: ReactNode }) => <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  return { invalidate, ...renderHook(() => useSwitchModel(), { wrapper }) }
}

describe('useSwitchModel', () => {
  it('fetches the versions list again after a failed switch', async () => {
    put.mockRejectedValueOnce({ status: 409, detail: 'That version did not pass the promotion check.' })
    const { result, invalidate } = setup()
    act(() => result.current.mutate('a2-tuned'))
    await waitFor(() => expect(result.current.isError).toBe(true))
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['models'] })
    expect(invalidate).not.toHaveBeenCalledWith({ queryKey: ['model'] })
  })

  it('refreshes everything that depends on the model after a successful switch', async () => {
    put.mockResolvedValueOnce({ data: { active: 'a2-tuned' } })
    const { result, invalidate } = setup()
    act(() => result.current.mutate('a2-tuned'))
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    for (const key of ['model', 'models', 'metrics', 'samples']) expect(invalidate).toHaveBeenCalledWith({ queryKey: [key] })
  })
})
