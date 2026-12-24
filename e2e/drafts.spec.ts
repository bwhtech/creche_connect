import { test, expect } from '@playwright/test'
import { api, as } from './helpers'

test.use(as('anita'))

test('a reply draft is still saved after visiting another thread first', async ({ page }) => {
  await page.goto('/c/')
  const boot = await page.evaluate(() => fetch('/api/method/creche_connect.api.get_boot').then((r) => r.json()))
  const place = boot.message.places.find((p: any) => p.place_name === 'Bodh Gaya').name
  const first = await api(page, 'creche_connect.api.create_thread', { title: `Draft one ${Date.now()}`, content: '<p>One</p>', places: [place] })
  const second = await api(page, 'creche_connect.api.create_thread', { title: `Draft two ${Date.now()}`, content: '<p>Two</p>', places: [place] })
  try {
    await page.goto(`/c/threads/${first.name}`)
    await page.locator('[contenteditable=true]').click()
    await page.keyboard.type('first draft')
    await page.getByRole('link', { name: 'Feed' }).first().click()
    await page.getByRole('link', { name: /^Draft two/ }).first().click()
    await page.waitForURL(new RegExp(second.name))
    await page.locator('[contenteditable=true]').click()
    await page.keyboard.type('second draft')
    await page.waitForTimeout(300)
    await page.reload()
    await expect(page.locator('[contenteditable=true]')).toHaveText('second draft')
  } finally {
    for (const t of [first, second]) await api(page, 'creche_connect.api.delete_message', { doctype: 'CrecheConnect Thread', name: t.name })
  }
})

test('a link to a deleted reply says the reply is gone', async ({ page }) => {
  await page.goto('/c/')
  const boot = await page.evaluate(() => fetch('/api/method/creche_connect.api.get_boot').then((r) => r.json()))
  const place = boot.message.places.find((p: any) => p.place_name === 'Bodh Gaya').name
  const thread = await api(page, 'creche_connect.api.create_thread', { title: `Gone reply ${Date.now()}`, content: '<p>Hi</p>', places: [place] })
  try {
    await page.goto(`/c/threads/${thread.name}?reply=missing-reply`)
    await expect(page.getByText('That reply is no longer available')).toBeVisible()
  } finally {
    await api(page, 'creche_connect.api.delete_message', { doctype: 'CrecheConnect Thread', name: thread.name })
  }
})
