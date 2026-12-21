import { test, expect } from '@playwright/test'
import { api, as } from './helpers'

test.use({ ...as('anita'), serviceWorkers: 'block', viewport: { width: 390, height: 740 } })

test('quick reaction taps show at once and save only the last choice', async ({ page }) => {
  await page.goto('/c/')
  const boot = await page.evaluate(() => fetch('/api/method/creche_connect.api.get_boot').then((r) => r.json()))
  const place = boot.message.places.find((p: any) => p.place_name === 'Bodh Gaya').name
  const { name: thread } = await api(page, 'creche_connect.api.create_thread', { title: `Tap reactions ${Date.now()}`, content: '<p>Hello</p>', places: [place] })
  const saved = () =>
    page.evaluate((name) => fetch(`/api/method/creche_connect.api.get_thread?name=${name}`).then((r) => r.json()).then((r) => Object.keys(r.message.reactions)), thread)
  try {
    await page.goto(`/c/threads/${thread}`)
    await page.getByRole('button', { name: 'Add reaction' }).first().click()
    await expect(page.getByRole('button', { name: 'React with 👍' })).toBeVisible()
    const sent: string[] = []
    page.on('request', (r) => r.url().includes('api.toggle_reaction') && sent.push(r.postDataJSON().emoji))
    const tap = (...emojis: string[]) =>
      page.evaluate((emojis) => emojis.forEach((e) => document.querySelector<HTMLElement>(`[aria-label="React with ${e}"]`)!.click()), emojis)

    await tap('👍', '👍', '👍', '❤️', '🎉')
    await expect(page.getByRole('button', { name: 'All 1' })).toBeVisible({ timeout: 300 })
    await expect.poll(saved).toEqual(['🎉'])
    expect(sent).toEqual(['🎉'])

    await tap('👍', '🎉')
    await page.waitForTimeout(1000)
    expect(sent).toEqual(['🎉'])

    await page.route(/api\.toggle_reaction/, async (route) => {
      await new Promise((r) => setTimeout(r, 900))
      await route.continue()
    })
    await tap('❤️')
    await expect.poll(() => sent.length).toBe(2)
    await tap('🙏')
    await expect.poll(saved).toEqual(['🙏'])
    expect(sent).toEqual(['🎉', '❤️', '🙏'])
    await page.unroute(/api\.toggle_reaction/)

    await page.route(/api\.toggle_reaction/, (route) => route.fulfill({ status: 500, json: {} }))
    await tap('👏')
    await expect(page.getByText('Could not save your reaction')).toBeVisible()
    await expect(page.getByRole('button', { name: '🙏 1' })).toBeVisible()
  } finally {
    await api(page, 'creche_connect.api.delete_message', { doctype: 'CrecheConnect Thread', name: thread })
  }
})
