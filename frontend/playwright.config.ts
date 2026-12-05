// Browser end-to-end tests (Playwright). Two ways to run:
//   npm run e2e                     starts its own back end and front end, then runs every flow
//   BASE_URL=https://... npm run e2e:smoke   runs only the @smoke flows against a deployed site
// The local run uses its own ports (8010, 5180) and a fresh temporary database, so it never touches a
// developer's running servers (8000, 5173) or their backend/app.db.
import { defineConfig, devices } from '@playwright/test'
import { existsSync, readdirSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = fileURLToPath(new URL('.', import.meta.url))
const deployed = process.env.BASE_URL
const API_PORT = 8010
const WEB_PORT = 5180
const E2E_DIST = 'node_modules/.e2e-dist' // build output for the browser tests; node_modules is never committed

/** The Python that has backend/requirements.txt installed: E2E_PYTHON, else the repo's .venv. */
function python(): string {
  if (process.env.E2E_PYTHON) return process.env.E2E_PYTHON
  const venv = resolve(here, '..', '.venv', ...(process.platform === 'win32' ? ['Scripts', 'python.exe'] : ['bin', 'python']))
  if (existsSync(venv)) return venv
  throw new Error('No Python found in ../.venv. Set E2E_PYTHON to the Python that has backend/requirements.txt installed.')
}

// Set once in the main process; worker processes inherit it, so every process agrees on the file.
if (!process.env.E2E_DB && !deployed) {
  // Each run's database stays open until its back end stops, so it is removed at the start of the next run.
  for (const old of readdirSync(tmpdir()).filter((f) => f.startsWith('spamsentinel-e2e-'))) {
    try {
      rmSync(join(tmpdir(), old), { force: true })
    } catch {
      // Still open (Windows: a back end from an interrupted run is alive). Leave it; this run uses a new file.
    }
  }
  process.env.E2E_DB = join(tmpdir(), `spamsentinel-e2e-${Date.now()}.db`)
}

export default defineConfig({
  testDir: './e2e',
  // Against a deployed site only the @smoke flows run: the others switch the model, register users and
  // upload batches, which must never happen on the live site.
  grep: deployed ? /@smoke/ : undefined,
  // One worker: every test shares the one back end and database, and the model switch is global.
  workers: 1,
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: deployed ?? `http://localhost:${WEB_PORT}`,
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: deployed ? undefined : [
    {
      command: `"${python()}" -m uvicorn app.main:app --port ${API_PORT}`,
      cwd: resolve(here, '..', 'backend'),
      url: `http://127.0.0.1:${API_PORT}/api/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        ...process.env,
        PYTHONNOUSERSITE: '1',
        // SQLAlchemy wants forward slashes, also on Windows.
        DATABASE_URL: `sqlite:///${(process.env.E2E_DB ?? '').replace(/\\/g, '/')}`,
        JWT_SECRET: 'e2e-only-secret-not-for-deployment',
        // The LLM second opinion is off for these runs: results must not depend on a GPU being present.
        LLM: 'off',
      },
    },
    {
      // A production build served by `vite preview`, not a second dev server: Vite refuses to start a dev server
      // while one is already running for this folder (a developer's own on 5173), and this also tests the real
      // build. It goes to its own folder, so a dist/ the developer made is left alone.
      command: `npx vite build --outDir ${E2E_DIST} --emptyOutDir && npx vite preview --outDir ${E2E_DIST} --port ${WEB_PORT} --strictPort`,
      cwd: here,
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: false,
      timeout: 120_000,
      // VITE_API_URL is fixed to the proxied path, so a value in the shell or .env.local cannot send the
      // test front end to another back end.
      env: { ...process.env, API_PROXY_TARGET: `http://127.0.0.1:${API_PORT}`, VITE_API_URL: '/api' },
    },
  ],
})
