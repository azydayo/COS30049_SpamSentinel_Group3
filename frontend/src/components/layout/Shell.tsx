// The signed-in layout (A1 design): a skip link, the sidebar with the brand mark, navigation, the user and Sign out,
// and the page area.
import { NavLink, Outlet } from 'react-router-dom'
import { useAuth } from '../../auth/AuthProvider'
import { BrandMark } from './BrandMark'
import { ServerBanner } from './ServerBanner'
import styles from './Shell.module.css'

const LINKS = [
  { to: '/dashboard', label: 'Dashboard' },
  { to: '/check', label: 'Check account' },
  { to: '/batch', label: 'Batch triage' },
  { to: '/insights', label: 'Insights' },
  { to: '/help', label: 'Help' },
]

export function Shell() {
  const { user, signOut } = useAuth()
  return (
    <div className={styles.shell}>
      <a className="skip-link" href="#main">Skip to the page</a>
      <aside className={styles.sidebar}>
        <div className={styles.brand}><BrandMark />SpamSentinel</div>
        <nav aria-label="Main">
          <ul className={styles.nav}>
            {LINKS.map((l) => (
              <li key={l.to}>
                <NavLink to={l.to} className={({ isActive }) => `${styles.link} ${isActive ? styles.active : ''}`}>
                  {l.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className={styles.account}>
          <div className={styles.user}>
            <span className={styles.muted}>Signed in as</span>
            <strong>{user?.username}</strong>
          </div>
          <button type="button" className="secondary" onClick={signOut}>
            Sign out
          </button>
        </div>
      </aside>
      <div className={styles.column}>
        <ServerBanner />
        <main id="main" tabIndex={-1} className={styles.main}>
          <Outlet />
        </main>
      </div>
    </div>
  )
}
