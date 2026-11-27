// Top-level error boundary: if rendering a page throws, show a short message with a Reload button instead of a blank page.
import { Component, type ErrorInfo, type ReactNode } from 'react'
import styles from '../styles/shared.module.css'

interface State {
  failed: boolean
}

export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { failed: false }

  static getDerivedStateFromError(): State {
    return { failed: true }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // Kept in the console for whoever debugs it; the page itself shows plain words only.
    console.error('Page failed to render', error, info.componentStack)
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <main className={styles.alert} role="alert">
        <p>Something went wrong on this page. Reload to try again.</p>
        <button type="button" onClick={() => window.location.reload()}>Reload</button>
      </main>
    )
  }
}
