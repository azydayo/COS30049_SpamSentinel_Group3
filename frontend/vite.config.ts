// Vite and Vitest config: React plugin, /api proxy to the FastAPI back end, jsdom for tests.
import react from '@vitejs/plugin-react'
import { configDefaults, defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  // The charting library (a partial Plotly bundle, about 1.4 MB) is its own lazy chunk, so the size warning is raised for it.
  build: { chunkSizeWarningLimit: 1600 },
  server: {
    // The browser tests start their own back end on another port and point the proxy at it.
    proxy: { '/api': process.env.API_PROXY_TARGET ?? 'http://localhost:8000' },
  },
  test: {
    environment: 'jsdom',
    // e2e/ holds the Playwright browser tests, which Playwright runs (npm run e2e), not Vitest.
    exclude: [...configDefaults.exclude, 'e2e/**'],
    coverage: { provider: 'v8', include: ['src/**'], reporter: ['text-summary', 'html', 'json-summary'] },
  },
})
