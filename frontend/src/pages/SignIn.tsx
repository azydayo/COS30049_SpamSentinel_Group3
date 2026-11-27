// Sign in / create account page. Errors from the API show beside the field they name, or above the form.
import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import type { ApiError } from '../api/types'
import { useAuth } from '../auth/AuthProvider'
import { BrandMark } from '../components/layout/BrandMark'
import { ServerBanner } from '../components/layout/ServerBanner'
import styles from './SignIn.module.css'

export function SignIn() {
  const { user, signIn, register } = useAuth()
  const navigate = useNavigate()
  const [mode, setMode] = useState<'signin' | 'register'>('signin')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<ApiError | null>(null)
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to="/dashboard" replace />

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      await (mode === 'signin' ? signIn : register)({ username: username.trim(), password })
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setError(err as ApiError)
    } finally {
      setBusy(false)
    }
  }

  const registering = mode === 'register'
  const fieldError = (name: string) => (error?.field === name ? error.detail : null)
  const formError = error && !['username', 'password'].includes(error.field ?? '') ? error.detail : null

  return (
    <>
      <ServerBanner />
      <div className={styles.page}>
        <p className={styles.brand}><BrandMark />SpamSentinel</p>
        <form className={styles.card} onSubmit={submit} noValidate>
          <h1>{registering ? 'Create an account' : 'Sign in to SpamSentinel'}</h1>
          <p className={styles.lead}>Triage suspected spam accounts with a model that shows its reasons.</p>
          {formError && (
            <p className={styles.formError} role="alert">
              {formError}
            </p>
          )}
          <div className={styles.field}>
            <label htmlFor="username">Username</label>
            <input
              id="username" autoComplete="username" required minLength={3} maxLength={40}
              value={username} onChange={(e) => setUsername(e.target.value)}
              aria-invalid={!!fieldError('username')} aria-describedby={fieldError('username') ? 'username-error' : undefined}
            />
            {fieldError('username') && <p id="username-error" className="field-error">{fieldError('username')}</p>}
          </div>
          <div className={styles.field}>
            <label htmlFor="password">Password</label>
            <input
              id="password" type="password" autoComplete={registering ? 'new-password' : 'current-password'} required minLength={6} maxLength={128}
              value={password} onChange={(e) => setPassword(e.target.value)}
              aria-invalid={!!fieldError('password')} aria-describedby={fieldError('password') ? 'password-error' : undefined}
            />
            {fieldError('password') && <p id="password-error" className="field-error">{fieldError('password')}</p>}
            {registering && <p className={styles.hint}>At least 6 characters.</p>}
          </div>
          <button type="submit" disabled={busy}>
            {busy ? 'Please wait' : registering ? 'Create account' : 'Sign in'}
          </button>
          <p className={styles.switch}>
            {registering ? 'Already have an account?' : 'New here?'}{' '}
            <button type="button" className={`secondary ${styles.linkButton}`} onClick={() => { setMode(registering ? 'signin' : 'register'); setError(null) }}>
              {registering ? 'Sign in' : 'Create an account'}
            </button>
          </p>
        </form>
      </div>
    </>
  )
}
