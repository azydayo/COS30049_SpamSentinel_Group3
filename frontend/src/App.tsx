// Providers and routes. Everything except /signin sits behind the sign-in guard and inside the Shell.
import { lazy, Suspense } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { AuthProvider, useAuth } from './auth/AuthProvider'
import { ErrorBoundary } from './components/ErrorBoundary'
import { Shell } from './components/layout/Shell'
import { ToastProvider } from './components/Toast'
import { SignIn } from './pages/SignIn'

// Loaded on demand so the charting library stays out of the first download.
const Dashboard = lazy(() => import('./pages/Dashboard'))
const Check = lazy(() => import('./pages/Check'))
const Batch = lazy(() => import('./pages/Batch'))
const Insights = lazy(() => import('./pages/Insights'))
const Help = lazy(() => import('./pages/Help'))

// Retry once, and only when the server was unreachable (status 0) or failed (5xx); a 4xx would just repeat
// the same answer, and a 401 must not fire auth:expired twice.
const retryOnce = (failureCount: number, error: unknown) => {
  const status = (error as { status?: number }).status ?? 0
  return failureCount < 1 && (status === 0 || status >= 500)
}
const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: retryOnce, refetchOnWindowFocus: false } },
})

/** Send signed-out visitors to /signin (an expired token lands here too). */
function RequireAuth() {
  const { user } = useAuth()
  const location = useLocation()
  if (!user) return <Navigate to="/signin" replace state={{ from: location.pathname }} />
  return <Shell />
}

export default function App() {
  return (
    // Outermost, so an error thrown while rendering any page shows a message and a Reload button, not a blank page.
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <BrowserRouter>
            <AuthProvider>
              <Routes>
                <Route path="/signin" element={<SignIn />} />
                <Route element={<RequireAuth />}>
                  <Route path="/dashboard" element={<Suspense fallback={<p role="status">Loading...</p>}><Dashboard /></Suspense>} />
                  <Route path="/check" element={<Suspense fallback={<p role="status">Loading...</p>}><Check /></Suspense>} />
                  <Route path="/batch" element={<Suspense fallback={<p role="status">Loading...</p>}><Batch /></Suspense>} />
                  <Route path="/insights" element={<Suspense fallback={<p role="status">Loading...</p>}><Insights /></Suspense>} />
                  <Route path="/help" element={<Suspense fallback={<p role="status">Loading...</p>}><Help /></Suspense>} />
                </Route>
                <Route path="*" element={<Navigate to="/dashboard" replace />} />
              </Routes>
            </AuthProvider>
          </BrowserRouter>
        </ToastProvider>
      </QueryClientProvider>
    </ErrorBoundary>
  )
}
