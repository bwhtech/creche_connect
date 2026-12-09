import { test, expect } from '@playwright/test'
import { as } from './helpers'

test.use(as('anita'))

test('the mobile compose header centers the audience count beside Post', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 740 })
  await page.goto('/c/new')
  await page.getByLabel('Search places').fill('Bodh Gaya')
  await page.getByLabel('Send to Bodh Gaya').click()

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
