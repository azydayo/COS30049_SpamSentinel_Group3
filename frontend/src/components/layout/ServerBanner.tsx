// Banner shown when the back end can't be reached (or has no model loaded); hides itself when it recovers.
import { useHealth } from '../../api/hooks'
import styles from './ServerBanner.module.css'

export function ServerBanner() {
  const health = useHealth()
  let message: string | null = null
  if (health.isError && health.error.status === 0) message = health.error.detail
  else if (health.data && !health.data.model_loaded) message = 'The server is running but no model is loaded. Checks and batches will fail until one is.'
  if (!message) return null
  return (
    <div className={styles.banner} role="alert">
      {message}
    </div>
  )
}
