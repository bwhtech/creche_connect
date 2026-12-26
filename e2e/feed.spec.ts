import { test, expect } from '@playwright/test'
import { api, as } from './helpers'

test.use({ ...as('meena'), serviceWorkers: 'block' })

test('the mobile feed opens with filters and no fixed title bar', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 740 })
  await page.goto('/c/')

  await expect(page.getByRole('radio', { name: 'All', exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Feed', exact: true })).toBeAttached()
  await expect(page.getByRole('banner')).toHaveCount(0, { timeout: 1000 })
})

test('the phone bars hide when scrolling down and return when scrolling up', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 400 })
  await page.goto('/c/')
  const top = page.getByTestId('feed-top-bar')
  const nav = page.locator('[data-slot=mobile-nav]')
  await expect(page.locator('fieldset').first()).toBeVisible()

  await page.mouse.move(200, 300)
  await page.mouse.wheel(0, 400)
  await expect(top).not.toBeInViewport()
  await expect(nav).not.toBeInViewport()

  await page.mouse.wheel(0, -100)
  await expect(top).toBeInViewport({ ratio: 1 })
  await expect(nav).toBeInViewport({ ratio: 1 })
})

test('tapping Feed while on the phone feed refreshes it and returns to the top', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 400 })
  await page.goto('/c/')
  await expect(page.locator('fieldset').first()).toBeVisible()
  await page.mouse.move(200, 300)
  await page.mouse.wheel(0, 400)
  await page.mouse.wheel(0, -100)
  const scroller = page.getByTestId('feed-top-bar').locator('..')
  await expect.poll(() => scroller.evaluate((el) => el.scrollTop)).toBeGreaterThan(0)

  const refreshed = page.waitForRequest(/get_threads/)
  await page.locator('[data-slot=mobile-nav]').getByRole('button', { name: 'Feed' }).click()
  await refreshed
  await expect.poll(() => scroller.evaluate((el) => el.scrollTop)).toBe(0)
})

test('the phone feed applies and removes a filter from the menu', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 740 })
  await page.goto('/c/')
  await page.getByRole('button', { name: 'More filters' }).click()
  await page.getByRole('menuitem', { name: 'Mentions' }).click()
  await expect(page).toHaveURL(/filter=mentions/)
  await page.getByRole('button', { name: 'Remove filter Mentions' }).click()
  await expect(page).not.toHaveURL(/filter=/)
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
  for (const width of [360, 320]) {
    await page.setViewportSize({ width, height: 740 })
    for (const row of [card, page.locator('fieldset').nth(1)]) {
      const { height, overflow, right } = await row.evaluate((el) => ({ height: el.clientHeight, overflow: el.scrollWidth - el.clientWidth, right: el.getBoundingClientRect().right }))
      expect(height).toBeLessThan(45)
      expect(overflow).toBe(0)
      expect(right).toBeLessThanOrEqual(width)
    }
  }

  const editor = page.locator('.reply-preview [contenteditable=true]')
  const placeholder = () => editor.locator('p').first().evaluate((p) => getComputedStyle(p, '::before').content)
  await page.locator('fieldset').nth(1).getByRole('button', { name: 'Show 128 replies', exact: true }).click()
  await expect.poll(placeholder).toBe('"Write a reply…"')
  await page.getByRole('button', { name: 'Hide replies', exact: true }).click()

  await card.getByRole('button', { name: 'Reply', exact: true }).click()
  await expect(editor).toBeFocused()
  await expect.poll(placeholder).toBe('"Write a reply…"')

  await editor.pressSequentially('My reply')
  await expect(editor).toHaveText('My reply')
  await expect.poll(placeholder).toBe('none')
  await expect(page).toHaveURL(/\/c\/$/)
})

test('switching the theme briefly adds a strip that iOS reads the status bar colour from', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/c/you')
  const strip = page.getByTestId('status-bar-tint')
  const dark = page.getByText('Dark mode', { exact: true })
  await expect(dark).toBeVisible()
  await expect(strip).toHaveCount(0)
  await dark.click()
  await expect(strip).toHaveCount(1)
  await expect(strip).toHaveCount(0)
})

test('unread threads do not make the page scroll past the app', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 700 })
  await page.route(/api\.get_threads/, async (route) => {
    const response = await route.fetch()
    const json = await response.json()
    for (const thread of json.message.threads) thread.unread = true
    await route.fulfill({ response, json })
  })
  await page.goto('/c/')
  await expect(page.getByText('Unread:').first()).toBeAttached()
  expect(await page.evaluate(() => document.documentElement.scrollHeight)).toBe(700)
})

test('reading or acknowledging a thread takes it off Unread and To acknowledge', async ({ page, browser }) => {
  const anita = await browser.newContext({ ...as('anita'), serviceWorkers: 'block' })
  const author = await anita.newPage()
  await author.goto('/c/')
  const title = `Please acknowledge ${Date.now()}`
  const { name } = await api(author, 'creche_connect.api.create_thread', { title, content: '<p>Read me</p>', places: ['BR-GAY-BDG'], ack_required: true })
  try {
    await page.setViewportSize({ width: 390, height: 740 })
    await page.goto('/c/?filter=unread')
    await page.getByText(title).click()
    await expect(page.getByRole('heading', { name: title })).toBeVisible()
    await page.goBack()
    await expect(page.getByRole('radio', { name: /^Unread/ })).toBeChecked()
    await expect(page.getByText(title)).toHaveCount(0)

    await page.goto('/c/?filter=ack')
    await expect(page.getByText(title)).toBeVisible()
    await page.getByRole('button', { name: 'Acknowledge' }).first().click()
    await expect(page.getByText(title)).toHaveCount(0)
  } finally {
    await api(author, 'creche_connect.api.delete_message', { doctype: 'CrecheConnect Thread', name })
    await anita.close()
  }
})

test('a feed photo opens and closes from the keyboard', async ({ page }) => {
  await page.route('**/api/method/creche_connect.api.get_threads*', async (route) => {
    const response = await route.fetch()
    const json = await response.json()
    json.message.threads[0].body = '<p>Today</p><img src="/assets/creche_connect/logo-small.png">'
    await route.fulfill({ response, json })
  })
  await page.goto('/c/')
  const photo = page.getByRole('button', { name: 'Open photo' }).first()
  for (const key of ['Enter', 'Space']) {
    await photo.press(key)
    await expect(page.getByRole('button', { name: 'Close' })).toBeFocused()
    await page.keyboard.press('Escape')
    await expect(photo).toBeFocused()
  }
})

test('acknowledging from Unread takes the thread off the list', async ({ page, browser }) => {
  const anita = await browser.newContext({ ...as('anita'), serviceWorkers: 'block' })
  const author = await anita.newPage()
  await author.goto('/c/')
  const title = `Acknowledge from Unread ${Date.now()}`
  const { name } = await api(author, 'creche_connect.api.create_thread', { title, content: '<p>Read me</p>', places: ['BR-GAY-BDG'], ack_required: true })
  try {
    await page.goto('/c/?filter=unread')
    const card = page.locator('.thread-card', { hasText: title })
    await expect(card).toBeVisible()
    await card.getByRole('button', { name: 'Acknowledge' }).click()
    await expect(card).toHaveCount(0)
  } finally {
    await api(author, 'creche_connect.api.delete_message', { doctype: 'CrecheConnect Thread', name })
    await anita.close()
  }
})
