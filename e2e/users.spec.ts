import { expect, test } from '@playwright/test'
import { as } from './helpers'

test.use(as('anita'))

test('an admin disables a user, which logs them out, and enables them again', async ({ page, browser }) => {
  const login = async () => {
    const context = await browser.newContext({ storageState: undefined })
    const res = await context.request.post('/api/method/login', { form: { usr: 'asha@crecheconnect.local', pwd: process.env.DEMO_PASSWORD || 'crecheconnect123' } })
    return { context, ok: res.ok() }
  }
  const { context: asha } = await login()
  const boot = () => asha.request.get('/api/method/creche_connect.api.get_boot')
  expect((await boot()).ok()).toBe(true)

  await page.goto('/c/users')
  await page.getByPlaceholder('Search users').fill('Asha')
  const toggle = async () => {
    await page.getByRole('button', { name: /^Edit Asha/ }).click()
    await page.getByRole('switch', { name: 'Active' }).click()
    await page.getByRole('button', { name: 'Save', exact: true }).click()
    await expect(page.getByRole('dialog')).toBeHidden()
  }
  await toggle()
  await expect(page.getByText('Disabled', { exact: true })).toBeVisible()
  expect((await boot()).status()).toBe(401)
  expect((await login()).ok).toBe(false)

  await toggle()
  await expect(page.getByText('Disabled', { exact: true })).toBeHidden()
  expect((await login()).ok).toBe(true)
})
