// Switching the active model version: only an admin can, and new checks use the version switched to.
import { expect, test } from '@playwright/test'
import { apiToken, auth, signIn, uniqueName } from './helpers'

test('admin switches the active model and back', async ({ page, request }) => {
  const headers = auth(await apiToken(request))
  try {
    await signIn(page)
    await page.getByRole('link', { name: 'Insights' }).click()
    const versions = page.getByRole('region', { name: 'Model versions table' })
    await versions.getByRole('button', { name: 'Make a2-tuned active' }).click()
    const dialog = page.getByRole('dialog', { name: 'Make a2-tuned the active model?' })
    await dialog.getByRole('button', { name: 'Make active' }).click()
    await expect(dialog).toBeHidden()
    await expect(versions.getByRole('rowheader', { name: /a2-tuned\s+Active/ })).toBeVisible()

    // A new check is scored by the version just switched to.
    const sample = (await (await request.get('/api/samples', { headers })).json())[0]
    const features = Object.fromEntries(Object.entries(sample.features).map(([k, v]) => [k, v ?? 0]))
    const check = await request.post('/api/predictions', { headers, data: { mode: 'features', features } })
    expect(check.ok()).toBeTruthy()
    const body = await check.json()
    expect(body.model_version).toBe('a2-tuned')
    await request.delete(`/api/predictions/${body.id}`, { headers })
  } finally {
    // Always switch back, so later tests and the demo see the usual model.
    const back = await request.put('/api/models/active', { headers, data: { version: 'a2-final' } })
    expect(back.ok()).toBeTruthy()
  }
  await page.reload()
  await expect(page.getByRole('region', { name: 'Model versions table' }).getByRole('rowheader', { name: /a2-final\s+Active/ })).toBeVisible()
})

test('a normal user cannot switch models', async ({ page, request }) => {
  const username = uniqueName('e2e')
  const password = 'e2e-password'

  // Create the account through the sign-in page, as a new user would.
  await page.goto('/signin')
  await page.getByRole('button', { name: 'Create an account' }).click()
  await expect(page.getByRole('heading', { name: 'Create an account' })).toBeVisible()
  await page.getByLabel('Username').fill(username)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  await expect(page.getByText('Signed in as')).toBeVisible()

  await page.getByRole('link', { name: 'Insights' }).click()
  await expect(page.getByText('An admin can switch the active version.')).toBeVisible()
  await expect(page.getByRole('button', { name: /^Make .+ active$/ })).toHaveCount(0)

  // The server refuses too, not just the page.
  const token = await apiToken(request, username, password)
  const res = await request.put('/api/models/active', { headers: auth(token), data: { version: 'a2-tuned' } })
  expect(res.status()).toBe(403)
  expect((await res.json()).detail).toBe('Admin access required.')
})
