// Vite and Vitest config: React plugin, /api proxy to the FastAPI back end, jsdom for tests.
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  // The charting library (a partial Plotly bundle, about 1.4 MB) is its own lazy chunk, so the size warning is raised for it.
  build: { chunkSizeWarningLimit: 1600 },
  server: {
    proxy: { '/api': 'http://localhost:8000' },
  },
  test: { environment: 'jsdom' },
})
