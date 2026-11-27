// Toast messages: confirm a save or show an error. Two live regions (polite for saves, assertive for errors) exist from
// the first render, so screen readers announce every message, including the first. The visible toasts sit apart from
// them with a Dismiss button each; saves disappear after 5 seconds, errors stay until dismissed.
import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react'
import styles from './Toast.module.css'

type Kind = 'success' | 'error'
interface ToastItem {
  id: number
  message: string
  kind: Kind
}
interface ToastApi {
  show: (message: string, kind?: Kind) => void
}

const ToastContext = createContext<ToastApi | null>(null)
const SUCCESS_MS = 5000

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const next = useRef(1)

  const dismiss = useCallback((id: number) => setItems((all) => all.filter((t) => t.id !== id)), [])
  const show = useCallback((message: string, kind: Kind = 'success') => {
    const id = next.current++
    setItems((all) => [...all, { id, message, kind }])
    if (kind === 'success') window.setTimeout(() => dismiss(id), SUCCESS_MS)
  }, [dismiss])

  const api = useMemo(() => ({ show }), [show])
  const said = (kind: Kind) => items.filter((t) => t.kind === kind).map((t) => <p key={t.id}>{t.message}</p>)
  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="visually-hidden" role="status" aria-live="polite">{said('success')}</div>
      <div className="visually-hidden" role="alert" aria-live="assertive">{said('error')}</div>
      {items.length > 0 && (
        <div className={styles.stack}>
          {items.map((t) => (
            <div key={t.id} className={`${styles.toast} ${t.kind === 'error' ? styles.error : ''}`}>
              <p className={styles.message}>
                {t.kind === 'error' && <span className={styles.kind}>Error: </span>}{t.message}
              </p>
              <button type="button" className={styles.dismiss} onClick={() => dismiss(t.id)} aria-label={`Dismiss: ${t.message}`}>
                Dismiss
              </button>
            </div>
          ))}
        </div>
      )}
    </ToastContext.Provider>
  )
}

export function useToast(): ToastApi {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used inside ToastProvider')
  return ctx
}
