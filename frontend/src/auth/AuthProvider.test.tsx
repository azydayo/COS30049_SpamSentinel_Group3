import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => {
  const show = vi.fn()
  return {
    login: vi.fn(),
    register: vi.fn(),
    toast: { show },
    show,
  }
})

vi.mock('../api/hooks', () => ({
  login: mocks.login,
  register: mocks.register,
}))

vi.mock('../components/Toast', () => ({
  useToast: () => mocks.toast,
}))

import { AuthProvider, useAuth } from './AuthProvider'

const credentials = { username: 'minh', password: 'secret123' }

function makeToken(name = 'minh', admin = false, exp = Math.floor(Date.now() / 1000) + 3600) {
  const payload = btoa(JSON.stringify({ name, admin, exp }))
  return `header.${payload}.signature`
}

function AuthView() {
  const { user, signIn, register, signOut } = useAuth()

  return (
    <div>
      <p>{user ? `${user.username} (${user.isAdmin ? 'admin' : 'user'})` : 'Signed out'}</p>
      <button onClick={() => void signIn(credentials).catch(() => undefined)}>Sign in</button>
      <button onClick={() => void register(credentials)}>Register</button>
      <button onClick={signOut}>Sign out</button>
    </div>
  )
}

function renderAuth() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })

  function Wrapper({ children }: { children: ReactNode }) {
    return (
      <QueryClientProvider client={queryClient}>
        <AuthProvider>{children}</AuthProvider>
      </QueryClientProvider>
    )
  }

  return { queryClient, ...render(<AuthView />, { wrapper: Wrapper }) }
}

afterEach(() => {
  cleanup()
  localStorage.clear()
})

beforeEach(() => {
  vi.clearAllMocks()
})

describe('AuthProvider', () => {
  it('starts signed out when there is no saved token', () => {
    renderAuth()

    expect(screen.getByText('Signed out')).toBeTruthy()
  })

  it('restores the user from a valid saved token', () => {
    localStorage.setItem('spamsentinel.token', makeToken('minh', true))

    renderAuth()

    expect(screen.getByText('minh (admin)')).toBeTruthy()
  })

  it('does not restore an expired token', () => {
    localStorage.setItem('spamsentinel.token', makeToken('minh', true, 1))

    renderAuth()

    expect(screen.getByText('Signed out')).toBeTruthy()
  })

  it('does not restore a malformed token', () => {
    localStorage.setItem('spamsentinel.token', 'not-a-valid-token')

    renderAuth()

    expect(screen.getByText('Signed out')).toBeTruthy()
  })

  it('signs in and saves the returned token', async () => {
    const session = {
      token: makeToken('minh', true),
      username: 'minh',
      is_admin: true,
    }
    mocks.login.mockResolvedValueOnce(session)

    renderAuth()
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    await waitFor(() => expect(screen.getByText('minh (admin)')).toBeTruthy())
    expect(mocks.login).toHaveBeenCalledWith(credentials)
    expect(localStorage.getItem('spamsentinel.token')).toBe(session.token)
  })

  it('registers a user and saves the returned token', async () => {
    const session = {
      token: makeToken('newuser', false),
      username: 'newuser',
      is_admin: false,
    }
    mocks.register.mockResolvedValueOnce(session)

    renderAuth()
    fireEvent.click(screen.getByRole('button', { name: 'Register' }))

    await waitFor(() => expect(screen.getByText('newuser (user)')).toBeTruthy())
    expect(mocks.register).toHaveBeenCalledWith(credentials)
    expect(localStorage.getItem('spamsentinel.token')).toBe(session.token)
  })

  it('keeps the user signed out when sign in fails', async () => {
    mocks.login.mockRejectedValueOnce(new Error('Wrong username or password.'))

    renderAuth()
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    await waitFor(() => expect(mocks.login).toHaveBeenCalledWith(credentials))
    expect(screen.getByText('Signed out')).toBeTruthy()
    expect(localStorage.getItem('spamsentinel.token')).toBeNull()
  })

  it('signs out, removes the token and clears cached data', () => {
    localStorage.setItem('spamsentinel.token', makeToken('minh', true))
    const { queryClient } = renderAuth()
    queryClient.setQueryData(['private-data'], { value: 'saved' })
    const clear = vi.spyOn(queryClient, 'clear')

    fireEvent.click(screen.getByRole('button', { name: 'Sign out' }))

    expect(screen.getByText('Signed out')).toBeTruthy()
    expect(localStorage.getItem('spamsentinel.token')).toBeNull()
    expect(clear).toHaveBeenCalledTimes(1)
    expect(queryClient.getQueryData(['private-data'])).toBeUndefined()
  })

  it('clears the user and cached data when the session expires', () => {
    localStorage.setItem('spamsentinel.token', makeToken('minh', true))
    const { queryClient } = renderAuth()
    queryClient.setQueryData(['private-data'], { value: 'saved' })
    const clear = vi.spyOn(queryClient, 'clear')

    act(() => {
      window.dispatchEvent(new Event('auth:expired'))
    })

    expect(screen.getByText('Signed out')).toBeTruthy()
    expect(clear).toHaveBeenCalledTimes(1)
    expect(queryClient.getQueryData(['private-data'])).toBeUndefined()
    expect(mocks.show).toHaveBeenCalledWith('Session expired. Please sign in again.', 'error')
  })

  it('removes the session-expired listener when the provider unmounts', () => {
    const { unmount } = renderAuth()
    unmount()

    act(() => {
      window.dispatchEvent(new Event('auth:expired'))
    })

    expect(mocks.show).not.toHaveBeenCalled()
  })
})
