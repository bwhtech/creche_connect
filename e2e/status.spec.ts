import { test, expect } from '@playwright/test'
import { as } from './helpers'

test.use(as('meena'))

test('an unknown link shows page not found', async ({ page }) => {
  await page.goto('/c/no-such-page')
  await expect(page.getByText('Page not found')).toBeVisible()
  await page.getByRole('link', { name: 'Back to feed' }).click()
  await expect(page).toHaveURL(/\/c\/?$/)
})

test('losing the connection shows the offline screen and keeps the page', async ({ page, context }) => {
  await page.goto('/c')
  const feed = page.getByRole('heading', { name: 'Feed' })
  await expect(feed).toBeVisible()
  await context.setOffline(true)
  await expect(page.getByText("You're offline")).toBeVisible()
  await context.setOffline(false)
  await expect(page.getByText("You're offline")).toHaveCount(0)
  await expect(page.locator('a[href*="/c/threads/"]').first()).toBeVisible()
})

test('the app opens offline once it has been loaded', async ({ page, context }) => {
  await page.goto('/c')
  await page.evaluate(() => navigator.serviceWorker.ready)
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Feed' })).toBeVisible()
  await context.setOffline(true)
  await page.reload()
  await expect(page.getByText("You're offline")).toBeVisible()
})

test.describe('without the service worker', () => {
  test.use({ serviceWorkers: 'block' })

  test('a page whose code fails to load reloads once, then says so', async ({ page }) => {
    await page.goto('/c/')
    await expect(page.getByRole('heading', { name: 'Feed' })).toBeVisible()
    await page.route(/\/assets\/creche_connect\/frontend\/assets\/Search-.*\.js/, (r) => r.abort())
    let loads = 0
    page.on('load', () => loads++)
    await page.locator('a[href$="/c/search"]').first().click()
    await expect(page.getByText('Could not load. Check your connection and try again.')).toBeVisible()
    expect(loads).toBe(1)
  })

  test('an unknown person shows page not found', async ({ page }) => {
    await page.goto('/c/people/nobody@crecheconnect.test')
    await expect(page.getByText('Page not found')).toBeVisible()
  })

  test('a profile that fails to load offers to try again', async ({ page }) => {
    await page.route(/get_threads.*author=/, (r) => r.abort())
    await page.goto('/c/people/anita@crecheconnect.local')
    await expect(page.getByText('Could not load posts')).toBeVisible()
    await page.unroute(/get_threads.*author=/)
    await page.getByRole('button', { name: 'Try again' }).click()
    await expect(page.getByText('Could not load posts')).toHaveCount(0)
  })

  test('a thread that fails to open from the feed offers to try again', async ({ page }) => {
    await page.goto('/c/')
    const card = page.locator('a[href*="/c/threads/"]').first()
    await expect(card).toBeVisible()
    await page.route(/get_thread\?/, (r) => r.abort())
    await card.click()
    await expect(page.getByText('Could not load this thread')).toBeVisible()
    await page.unroute(/get_thread\?/)
    await page.getByRole('button', { name: 'Try again' }).click()
    await expect(page.getByText('Could not load this thread')).toHaveCount(0)
  })

  test('a server error on a thread is not shown as no access', async ({ page }) => {
    await page.goto('/c/')
    const href = await page.locator('a[href*="/c/threads/"]').first().getAttribute('href')
    await page.route(/get_thread\?/, (r) => r.fulfill({ status: 500, json: { exc_type: 'InternalError' } }))
    await page.goto(href!)
    await expect(page.getByText('Could not load this thread')).toBeVisible()
    await expect(page.getByText("You can't see this thread")).toHaveCount(0)
  })

  test('a logged-out request says so instead of a technical message', async ({ page, context }) => {
    await page.goto('/c/')
    const save = page.getByRole('button', { name: 'Save' }).first()
    await expect(save).toBeVisible()
    await context.clearCookies()
    await save.click()
    await expect(page.getByText("You've been logged out. Reload CrecheConnect to log in again.")).toBeVisible()
  })
})
