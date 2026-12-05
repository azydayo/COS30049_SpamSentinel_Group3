// Checking one account: by profile and tweets, by sample, and that bad input never reaches the server.
import { expect, test, type Page } from '@playwright/test'
import { apiToken, auth, signIn } from './helpers'

const LABEL_WORDS = /Likely spam|Needs review|Likely genuine/
const TWEETS = Array.from({ length: 12 }, (_, i) => `Today I am sharing a normal project update number ${i + 1}.`).join('\n\n')

// Checks created by a test, deleted after it so a run against a deployed site leaves nothing behind.
let created: number[] = []

test.beforeEach(async ({ page }) => {
  created = []
  // Remember the id of every check the page creates.
  page.on('response', async (res) => {
    if (res.request().method() === 'POST' && res.url().endsWith('/api/predictions') && res.ok()) {
      created.push((await res.json()).id)
    }
  })
  await signIn(page)
  await page.getByRole('link', { name: 'Check account' }).click()
  await expect(page.getByRole('heading', { name: 'Check account', level: 1 })).toBeVisible()
})

test.afterEach(async ({ request }) => {
  if (!created.length) return
  const headers = auth(await apiToken(request))
  for (const id of created) {
    expect((await request.delete(`/api/predictions/${id}`, { headers })).status()).toBe(204)
  }
  const left = await (await request.get('/api/predictions', { headers })).json()
  expect(left.filter((c: { id: number }) => created.includes(c.id))).toEqual([])
})

/** Collect every request the page sends to the scoring endpoint. */
function watchScoring(page: Page): string[] {
  const sent: string[] = []
  page.on('request', (req) => { if (req.method() === 'POST' && req.url().endsWith('/api/predictions')) sent.push(req.url()) })
  return sent
}

const result = (page: Page) => page.getByRole('region', { name: 'Result' })

test('@smoke check one account', async ({ page }) => {
  await page.getByRole('tab', { name: 'Profile and tweets' }).click()
  await page.getByLabel('Screen name').fill('test_account')
  await page.getByLabel('Followers').fill('120')
  await page.getByLabel('Following').fill('150')
  await page.getByLabel('Total posts').fill('900')
  await page.getByLabel('Bio').fill('Software developer.')
  await page.getByLabel('Tweets', { exact: true }).fill(TWEETS)
  await expect(page.getByText('12 tweets found')).toBeVisible()

  const scored = page.waitForResponse((r) => r.request().method() === 'POST' && r.url().endsWith('/api/predictions'))
  await page.getByRole('button', { name: 'Score this account' }).click()
  expect((await scored).status()).toBe(200)

  await expect(result(page).getByText(/Spam score \d\.\d\d/)).toBeVisible()
  await expect(result(page).getByText(LABEL_WORDS).first()).toBeVisible()
  await expect(result(page).getByRole('list', { name: 'Reasons for this score, largest first' })).toBeVisible()
  await expect(result(page).locator('.js-plotly-plot').first()).toBeVisible()
  expect(created).toHaveLength(1)
})

test('the LLM second-opinion card explains when the LLM cannot run', async ({ page }) => {
  test.skip(!!process.env.BASE_URL, 'a deployed site may have the LLM switched on')
  await page.getByRole('tab', { name: 'Profile and tweets' }).click()
  await page.getByRole('button', { name: 'Fill with an example' }).click()
  await page.getByRole('button', { name: 'Score this account' }).click()
  const card = result(page).getByRole('region', { name: 'LLM second opinion' })
  await expect(card.getByText(/Not available on this server\. The LLM second opinion is switched off/)).toBeVisible()
  await expect(card.getByRole('button', { name: 'Ask the LLM' })).toHaveCount(0)
  expect(created).toHaveLength(1)
})

test('a sample account gives a result and shows its known label', async ({ page }) => {
  const select = page.getByRole('combobox', { name: 'Sample account' })
  await select.selectOption({ index: 1 })
  await page.getByRole('button', { name: 'Score this account' }).click()
  await expect(result(page).getByText(/Known label for this sample: /)).toBeVisible()
  await expect(result(page).getByText(LABEL_WORDS).first()).toBeVisible()
})

test('invalid input is stopped before it is sent', async ({ page }) => {
  const sent = watchScoring(page)
  await page.getByRole('tab', { name: 'Profile and tweets' }).click()
  await page.getByLabel('Screen name').fill('test_account')
  await page.getByLabel('Followers').fill('-1')
  await page.getByLabel('Following').fill('1.5')
  await page.getByLabel('Total posts').fill('')
  await page.getByRole('button', { name: 'Score this account' }).click()

  await expect(page.getByText('Enter 0 or more.')).toBeVisible()
  await expect(page.getByText('Enter a whole number.')).toBeVisible()
  await expect(page.getByText('Enter a number.')).toBeVisible()
  await expect(page.getByText('Paste at least one tweet. Separate tweets with a blank line.').last()).toBeVisible()
  await expect(page.getByLabel('Followers')).toHaveAttribute('aria-invalid', 'true')
  await expect(result(page).getByRole('heading', { name: 'No result yet' })).toBeVisible()
  expect(sent).toEqual([])
})

test('the features tab rejects an out-of-range value', async ({ page }) => {
  const sent = watchScoring(page)
  await page.getByRole('tab', { name: 'Features' }).click()
  await page.getByRole('button', { name: 'Fill with typical values' }).click()
  const first = page.getByRole('tabpanel').locator('input').first()
  await first.fill('-5')
  await page.getByRole('button', { name: 'Score this account' }).click()
  await expect(first).toHaveAttribute('aria-invalid', 'true')
  await expect(page.getByText('Enter 0 or more.')).toBeVisible()
  expect(sent).toEqual([])
})
