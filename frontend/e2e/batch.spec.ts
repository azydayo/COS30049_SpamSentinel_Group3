// Batch triage: upload a CSV, watch it score, review a row, export, and the problems a bad file shows.
import { expect, test, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { apiToken, auth, signIn } from './helpers'

const fixture = (name: string) => fileURLToPath(new URL(`./fixtures/${name}`, import.meta.url))

// Batches created by a test, deleted after it.
let created: number[] = []

test.beforeEach(async ({ page }) => {
  created = []
  await signIn(page)
  await page.getByRole('link', { name: 'Batch triage' }).click()
  await expect(page.getByRole('heading', { name: 'Batch triage', level: 1 })).toBeVisible()
})

test.afterEach(async ({ request }) => {
  if (!created.length) return
  const headers = auth(await apiToken(request))
  const left = await (await request.get('/api/batches', { headers })).json()
  for (const id of created) {
    // The delete test removes its own batch through the page; only delete what is still there.
    if (left.some((b: { id: number }) => b.id === id)) {
      expect((await request.delete(`/api/batches/${id}`, { headers })).ok()).toBeTruthy()
    }
  }
})

/** Click Upload and score, and record the new batch's id from the server's answer (for clean-up). */
async function clickUpload(page: Page): Promise<number> {
  const posted = page.waitForResponse((r) => r.request().method() === 'POST' && r.url().endsWith('/api/batches'))
  await page.getByRole('button', { name: 'Upload and score' }).click()
  const res = await posted
  expect(res.ok()).toBeTruthy()
  const id: number = (await res.json()).id
  created.push(id)
  return id
}

/** Choose a fixture file, check the browser's verdict, upload it and wait until every row is scored. */
async function uploadAndScore(page: Page, file: string, rows: number): Promise<number> {
  await page.getByLabel('Drop a CSV file here, or choose one').setInputFiles(fixture(file))
  await expect(page.getByText(`${file}: ${rows} account${rows === 1 ? '' : 's'} ready to score.`)).toBeVisible()
  // Scoring progress arrives as a live event stream; the page must open it after the upload.
  const stream = page.waitForRequest((r) => /\/api\/batches\/\d+\/events/.test(r.url()))
  const id = await clickUpload(page)
  await stream
  await expect(page.getByText(`0 of ${rows} reviewed`)).toBeVisible()
  await expect(page.getByText(`Page 1 of 1 (${rows} accounts)`)).toBeVisible()
  return id
}

test('upload a batch and watch it score', async ({ page }) => {
  await uploadAndScore(page, 'batch-small.csv', 12)
  const queue = page.getByRole('region', { name: 'Queue table' })
  await expect(queue.getByRole('row')).toHaveCount(13) // header + 12 accounts
  await expect(queue.getByText('sample-S01')).toBeVisible()
  await expect(page.getByText(/Model a2-final\. Scored with band 0\.35–0\.65\./)).toBeVisible()
  await expect(page.locator('.js-plotly-plot').first()).toBeVisible() // the score histogram
  expect(created).toHaveLength(1)
})

test('review a row and the reviewed count moves', async ({ page }) => {
  await uploadAndScore(page, 'batch-small.csv', 12)
  await page.getByRole('button', { name: /^Review row \d+, sample-S01$/ }).click()

  const dialog = page.getByRole('dialog', { name: 'Review account sample-S01' })
  await expect(dialog).toBeVisible()
  await dialog.getByRole('button', { name: 'Save decision' }).click()
  await expect(dialog.getByText('Choose Spam, Genuine or Escalate.')).toBeVisible() // no decision yet
  await dialog.getByRole('radio', { name: /^Spam/ }).check()
  await dialog.getByLabel('Notes (optional)').fill('Checked by the browser test.')
  await dialog.getByRole('button', { name: 'Save decision' }).click()

  await expect(dialog).toBeHidden()
  await expect(page.getByText('1 of 12 reviewed')).toBeVisible()
  await expect(page.getByRole('button', { name: /^Change decision for row \d+, sample-S01$/ })).toBeVisible()
})

test('export downloads a CSV with the saved decision', async ({ page, request }) => {
  const id = await uploadAndScore(page, 'batch-small.csv', 12)
  // Save one decision through the API, so this test checks only the export.
  const headers = auth(await apiToken(request))
  const batch = await (await request.get(`/api/batches/${id}`, { headers })).json()
  const row = batch.accounts.find((a: { account_ref: string }) => a.account_ref === 'sample-S02').row
  const saved = await request.put(`/api/batches/${id}/accounts/${row}/review`, { headers, data: { decision: 'genuine', notes: '' } })
  expect(saved.ok()).toBeTruthy()

  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download review CSV' }).click()
  const file = await (await download).path()
  const [header, ...lines] = readFileSync(file, 'utf8').trim().split(/\r?\n/)
  expect(lines).toHaveLength(12)
  const cols = header.split(',')
  const s02 = lines.map((l) => l.split(',')).find((c) => c[cols.indexOf('account_ref')] === 'sample-S02')
  expect(s02?.[cols.indexOf('decision')]).toBe('genuine')
})

test('a file with bad rows lists them and uploads only the good row', async ({ page }) => {
  await page.getByLabel('Drop a CSV file here, or choose one').setInputFiles(fixture('batch-bad.csv'))
  await expect(page.getByText('batch-bad.csv: 1 account ready to score. 2 problems found; rows with problems are skipped.')).toBeVisible()
  const problems = page.getByRole('list', { name: 'Row problems' })
  await expect(problems.getByText(/^Row 1, hashtags_per_tweet_max: /)).toBeVisible()
  await expect(problems.getByText(/^Row 2, hashtags_per_tweet_min: /)).toBeVisible()
  await clickUpload(page)
  await expect(page.getByText('0 of 1 reviewed')).toBeVisible()
})

test('a file with no good rows cannot be uploaded', async ({ page, request }) => {
  const headers = auth(await apiToken(request))
  const before = (await (await request.get('/api/batches', { headers })).json()).length
  await page.getByLabel('Drop a CSV file here, or choose one').setInputFiles(fixture('batch-all-bad.csv'))
  await expect(page.getByText('batch-all-bad.csv: no valid rows, so nothing can be scored. 2 problems found; rows with problems are skipped.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Upload and score' })).toBeDisabled()
  expect((await (await request.get('/api/batches', { headers })).json()).length).toBe(before)
})

test('delete batch removes it after confirming', async ({ page, request }) => {
  const id = await uploadAndScore(page, 'batch-small.csv', 12)
  await page.getByRole('button', { name: 'Delete batch' }).click()
  const dialog = page.getByRole('dialog', { name: 'Delete this batch?' })
  await expect(dialog).toBeVisible()
  await dialog.getByRole('button', { name: 'Delete batch' }).click()
  await expect(dialog).toBeHidden()
  const headers = auth(await apiToken(request))
  const left = await (await request.get('/api/batches', { headers })).json()
  expect(left.some((b: { id: number }) => b.id === id)).toBe(false)
})
