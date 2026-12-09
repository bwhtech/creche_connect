import { test, expect } from '@playwright/test'
import { as } from './helpers'

test.use({ ...as('meena'), serviceWorkers: 'block' })

test('the mobile feed opens with filters and no fixed title bar', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 740 })
  await page.goto('/c/')

  await expect(page.getByRole('radio', { name: 'All', exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Feed', exact: true })).toBeAttached()
  await expect(page.getByRole('banner')).toHaveCount(0, { timeout: 1000 })
})

test('a crowded phone card keeps its actions on one line and replies open in the feed', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 740 })
  const users = Array.from({ length: 12 }, (_, i) => `user${i}`)
  const crowded = { reactions: { '👏': users, '👍': users, '❤️': users }, reshares: users, canReshare: true, canReply: true }
  await page.route('**/api/method/creche_connect.api.get_threads*', async (route) => {
    const response = await route.fetch()
    const json = await response.json()
    json.message.threads.forEach((t: any, i: number) => Object.assign(t, crowded, { replyCount: i ? 128 : 0 }))
    await route.fulfill({ response, json })
  })
  await page.goto('/c/')

  const card = page.locator('fieldset').first()
  for (const row of [card, page.locator('fieldset').nth(1)]) {
    const { height, overflow } = await row.evaluate((el) => ({ height: el.clientHeight, overflow: el.scrollWidth - el.clientWidth }))
    expect(height).toBeLessThan(45)
    expect(overflow).toBe(0)
  }

  await card.getByRole('button', { name: 'Reply', exact: true }).click()
  await expect(page.locator('.reply-preview [contenteditable=true]')).toBeVisible()
  await expect(page).toHaveURL(/\/c\/$/)
})
