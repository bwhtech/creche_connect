import { test, expect } from '@playwright/test'
import { as } from './helpers'

test.use(as('anita'))

test('the mobile compose header centers the audience count beside Post', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 740 })
  await page.goto('/c/new')
  await page.getByRole('button', { name: 'Who is this for?' }).click()
  await page.getByLabel('Search places').fill('Bodh Gaya')
  await page.getByLabel('Send to Bodh Gaya').click()
  await page.getByRole('button', { name: /^Done/ }).click()

  const heading = page.getByRole('heading', { name: 'New thread' })
  const header = page.getByRole('banner').filter({ has: heading })
  const count = header.getByText(/^\d+ people$/)
  const post = header.getByRole('button', { name: 'Post', exact: true })
  await expect(count).toBeVisible()

  const [countText, postButton] = await Promise.all([
    count.evaluate((el) => {
      const text = document.createRange()
      text.selectNodeContents(el)
      const { top, bottom } = text.getBoundingClientRect()
      return (top + bottom) / 2
    }),
    post.evaluate((el) => {
      const { top, bottom } = el.getBoundingClientRect()
      return (top + bottom) / 2
    }),
  ])
  expect(Math.abs(countText - postButton)).toBeLessThanOrEqual(2)
})

test('on phones, posting without a place opens the audience sheet and replies can be turned off', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 740 })
  await page.goto('/c/new')
  await page.getByLabel('Topic').fill('Attendance register')
  await page.getByRole('button', { name: 'Post', exact: true }).click()

  const audience = page.getByRole('dialog', { name: 'Who is this for?' })
  await audience.getByLabel('Search places').fill('Bodh Gaya')
  await audience.getByLabel('Send to Bodh Gaya').click()
  await audience.getByRole('button', { name: /^Done · \d+ people$/ }).click()
  await expect(audience).toBeHidden()
  await expect(page.getByRole('button', { name: 'Bodh Gaya', exact: true })).toBeVisible()

  await page.getByRole('button', { name: 'Everyone can reply' }).click()
  await page.getByRole('radio', { name: 'Announcement, replies off' }).check()
  await page.getByRole('button', { name: 'Done', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Replies off' })).toBeVisible()
})
