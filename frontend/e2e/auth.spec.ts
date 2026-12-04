// Signing in and out, the health check, and that a local run never uses the developer's database.
import { expect, test } from '@playwright/test'
import { existsSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { apiToken, auth, signIn } from './helpers'

test('@smoke health reports the model loaded', async ({ request }) => {
  const res = await request.get('/api/health')
  expect(res.ok()).toBeTruthy()
  expect(await res.json()).toEqual({ status: 'ok', model_loaded: true })
})

test('@smoke demo can sign in and reach the dashboard', async ({ page }) => {
  await signIn(page)
  await expect(page).toHaveURL(/\/dashboard$/)
  await expect(page.getByRole('heading', { name: 'Dashboard', level: 1 })).toBeVisible()
  await expect(page.getByRole('complementary').or(page.locator('aside')).getByText('demo', { exact: true })).toBeVisible()
})

test('@smoke Insights shows the active version', async ({ page, request }) => {
  const token = await apiToken(request)
  const model = await (await request.get('/api/model', { headers: auth(token) })).json()
  await signIn(page)
  await page.getByRole('link', { name: 'Insights' }).click()
  await expect(page.getByRole('heading', { name: 'Insights', level: 1 })).toBeVisible()
  await expect(page.getByText(model.version).first()).toBeVisible()
  await expect(page.locator('.js-plotly-plot').first()).toBeVisible()
})

test('wrong password shows the error and stays on sign-in', async ({ page }) => {
  await page.goto('/signin')
  await page.getByLabel('Username').fill('demo')
  await page.getByLabel('Password').fill('not-the-password')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  // The page also has an empty live region with role="alert" for announcements, so match the text.
  await expect(page.getByRole('alert').filter({ hasText: 'Wrong username or password.' })).toBeVisible()
  await expect(page).toHaveURL(/\/signin$/)
})

test('signing out returns to sign-in and protects the pages', async ({ page }) => {
  await signIn(page)
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page).toHaveURL(/\/signin$/)
  await page.goto('/check')
  await expect(page).toHaveURL(/\/signin$/)
  await expect(page.getByRole('heading', { name: 'Sign in to SpamSentinel' })).toBeVisible()
})

test('the local run uses its own temporary database', async () => {
  test.skip(!!process.env.BASE_URL, 'only meaningful when Playwright started the back end')
  const db = process.env.E2E_DB ?? ''
  const devDb = resolve(fileURLToPath(new URL('.', import.meta.url)), '..', '..', 'backend', 'app.db')
  expect(resolve(db).startsWith(resolve(tmpdir()))).toBe(true)
  expect(resolve(db)).not.toBe(devDb)
  expect(existsSync(db)).toBe(true) // the back end created it on start-up
})
