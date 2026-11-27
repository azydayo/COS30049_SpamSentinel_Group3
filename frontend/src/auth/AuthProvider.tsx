// Holds the signed-in user, restores it from the stored token, and signs out when the token expires.
import { useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { login, register, type Credentials } from '../api/hooks'
import type { Session } from '../api/types'
import { useToast } from '../components/Toast'
import { clearToken, getToken, setToken } from './token'

export interface User {
  username: string
  isAdmin: boolean
}

interface AuthValue {
  user: User | null
  signIn: (c: Credentials) => Promise<void>
  register: (c: Credentials) => Promise<void>
  signOut: () => void
}

const AuthContext = createContext<AuthValue | null>(null)

/** Read the username and admin flag from the token's payload (the server checks the signature, not us). */
function userFromToken(token: string | null): User | null {
  if (!token) return null
  try {
    const payload = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')))
    if (typeof payload.exp === 'number' && payload.exp * 1000 <= Date.now()) return null
    return { username: String(payload.name), isAdmin: Boolean(payload.admin) }
  } catch {
    return null
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [user, setUser] = useState<User | null>(() => userFromToken(getToken()))

  const start = useCallback((s: Session) => {
    setToken(s.token)
    setUser({ username: s.username, isAdmin: s.is_admin })
  }, [])

  const signOut = useCallback(() => {
    clearToken()
    setUser(null)
    qc.clear() // the next person to sign in must not see this user's cached data
  }, [qc])

  // The client fires this on any 401 outside sign-in; the route guard then sends the user to /signin.
  useEffect(() => {
    const onExpired = () => {
      setUser(null)
      qc.clear()
      toast.show('Session expired. Please sign in again.', 'error')
    }
    window.addEventListener('auth:expired', onExpired)
    return () => window.removeEventListener('auth:expired', onExpired)
  }, [qc, toast])

  const value = useMemo<AuthValue>(
    () => ({
      user,
      signIn: async (c) => start(await login(c)),
      register: async (c) => start(await register(c)),
      signOut,
    }),
    [user, start, signOut],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
