import { test, expect } from '@playwright/test'
import { api, as } from './helpers'

test.use({ ...as('anita'), serviceWorkers: 'block' })

test('quick repeat taps on a poll save one vote, and a failed vote says so', async ({ page }) => {
  await page.goto('/c/')
  const boot = await page.evaluate(() => fetch('/api/method/creche_connect.api.get_boot').then((r) => r.json()))
  const place = boot.message.places.find((p: any) => p.place_name === 'Bodh Gaya').name
  const { name: thread } = await api(page, 'creche_connect.api.create_thread', { title: `Tap poll ${Date.now()}`, content: '<p>Pick a day</p>', places: [place], poll_options: ['Monday', 'Friday'] })
  try {
    await page.goto(`/c/threads/${thread}`)
    const monday = page.getByRole('button', { name: 'Monday' })
    let votes = 0
    page.on('request', (r) => r.url().includes('api.vote') && votes++)

    const saved = page.waitForResponse(/api\.vote/)
    await monday.evaluate((b: HTMLElement) => [1, 2, 3, 4].forEach(() => b.click()))
    expect((await saved).ok()).toBe(true)
    await expect(monday).toHaveAttribute('aria-pressed', 'true')
    expect(votes).toBe(1)

    await page.route(/api\.vote/, (r) => r.fulfill({ status: 500, json: { exc_type: 'OperationalError' } }))
    await page.getByRole('button', { name: 'Friday' }).click()
    await expect(page.getByText('Could not save your vote')).toBeVisible()
    await expect(monday).toHaveAttribute('aria-pressed', 'true')
  } finally {
    await api(page, 'creche_connect.api.delete_message', { doctype: 'CrecheConnect Thread', name: thread })
  }
})

test('reacting too many times says to wait', async ({ page }) => {
  await page.route(/api\.toggle_reaction/, (r) => r.fulfill({ status: 429, json: { exc_type: 'RateLimitExceededError' } }))
  await page.goto('/c/')
  await page.getByRole('button', { name: 'Add reaction' }).first().click()
  await page.getByRole('button', { name: /^React with/ }).first().click()
  await expect(page.getByText('Too many requests. Wait a minute and try again.')).toBeVisible()
  await expect(page.getByText('Could not save your reaction')).toBeHidden()
})
