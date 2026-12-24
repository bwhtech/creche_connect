import { test, expect } from '@playwright/test'
import { as } from './helpers'

test.use(as('anita'))

test('the mobile compose bottom bar shows the place with its reach', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 740 })
  await page.goto('/c/new')
  await page.getByRole('button', { name: 'Who is this for?' }).click()
  await page.getByLabel('Search places').fill('Bodh Gaya')
  await page.getByLabel('Send to Bodh Gaya').click()
  await page.getByRole('button', { name: /^Done/ }).click()
  await expect(page.getByRole('button', { name: /^Bodh Gaya · \d+ (people|person)$/ })).toBeVisible()
})

test('on phones, posting without a place opens the audience sheet and replies can be turned off', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 740 })
  await page.goto('/c/new')
  await page.getByLabel('Topic').fill('Attendance register')
  await page.getByRole('button', { name: 'Post', exact: true }).click()

  const audience = page.getByRole('dialog', { name: 'Who is this for?' })
  await audience.getByLabel('Search places').fill('Bodh Gaya')
  await audience.getByLabel('Send to Bodh Gaya').click()
  await audience.getByRole('button', { name: /^Done · \d+ (people|person)$/ }).click()
  await expect(audience).toBeHidden()
  await expect(page.getByRole('button', { name: /^Bodh Gaya · / })).toBeVisible()

  await page.getByRole('button', { name: 'Thread rules' }).click()
  await page.getByRole('radio', { name: 'Announcement, replies off' }).check()
  await page.getByRole('button', { name: 'Done', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Replies off' })).toBeVisible()
})
