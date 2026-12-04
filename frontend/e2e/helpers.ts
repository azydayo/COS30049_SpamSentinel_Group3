// Shared steps for the browser tests: sign in through the page, or get a token for direct API calls.
import { expect, type APIRequestContext, type Page } from '@playwright/test'

export const DEMO = { username: 'demo', password: process.env.E2E_DEMO_PASSWORD ?? 'spamsentinel-demo' }

/** A username no earlier run has taken (3 to 40 characters, as the API requires). */
export function uniqueName(prefix: string): string {
  return `${prefix}${Date.now().toString(36)}${Math.floor(Math.random() * 1e4)}`
}

/** Sign in through the sign-in page and wait for the signed-in layout. */
export async function signIn(page: Page, username = DEMO.username, password = DEMO.password): Promise<void> {
  await page.goto('/signin')
  await page.getByLabel('Username').fill(username)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByText('Signed in as')).toBeVisible()
}

/** A bearer token from POST /api/login, for setting up or cleaning up through the API. */
export async function apiToken(request: APIRequestContext, username = DEMO.username, password = DEMO.password): Promise<string> {
  const res = await request.post('/api/login', { data: { username, password } })
  expect(res.ok(), `login as ${username}`).toBeTruthy()
  return (await res.json()).token
}

export const auth = (token: string) => ({ Authorization: `Bearer ${token}` })
