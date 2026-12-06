import { test, expect } from '@playwright/test'
import { as } from './helpers'

test.use(as('meena'))

test('the mobile feed opens with filters and no fixed title bar', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 740 })
  await page.goto('/c/')

  await expect(page.getByRole('radio', { name: 'All', exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Feed', exact: true })).toBeAttached()
  await expect(page.getByRole('banner')).toHaveCount(0, { timeout: 1000 })
})
