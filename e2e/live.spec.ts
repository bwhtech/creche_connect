import { test, expect } from '@playwright/test'
import { api, as } from './helpers'

test('reactions and votes show live for other people without reloading the feed', async ({ browser }) => {
  const anita = await (await browser.newContext({ ...as('anita'), serviceWorkers: 'block' })).newPage()
  const meena = await (await browser.newContext({ ...as('meena'), serviceWorkers: 'block' })).newPage()
  await meena.goto('/c/')
  await anita.goto('/c/')
  const boot = await anita.evaluate(() => fetch('/api/method/creche_connect.api.get_boot').then((r) => r.json()))
  const place = boot.message.places.find((p: any) => p.place_name === 'Bodh Gaya').name
  const title = `Live poll ${Date.now()}`
  const { name: thread } = await api(anita, 'creche_connect.api.create_thread', { title, content: '<p>Pick a day</p>', places: [place], poll_options: ['Monday', 'Friday'] })

  const connected = anita.waitForResponse(async (r) => r.url().includes('/socket.io/') && (await r.text()).includes('40/'))
  await anita.reload()
  await connected
  const card = anita.locator('a, article, div').filter({ has: anita.getByText(title) }).filter({ has: anita.locator('fieldset') }).last()
  await expect(card.getByText('Monday')).toBeVisible()
  const feedLoads: string[] = []
  anita.on('request', (r) => r.url().includes('get_threads') && feedLoads.push(r.url()))

  const react = () => api(meena, 'creche_connect.api.toggle_reaction', { doctype: 'CrecheConnect Thread', name: thread, emoji: '🎉' })
  await react()
  await expect(card.getByText('🎉')).toBeVisible()

  const option = await meena.evaluate(
    (name) => fetch(`/api/method/creche_connect.api.get_thread?name=${name}`).then((r) => r.json()).then((r) => r.message.poll.options[0].id),
    thread,
  )
  await api(meena, 'creche_connect.api.vote', { thread, option })
  await expect(card.getByText('100%')).toBeVisible()
  expect(feedLoads).toEqual([])

  await card.getByText(title).click()
  await expect(anita).toHaveURL(/\/threads\//)
  await expect(anita.getByText('🎉')).toBeVisible()
  await react()
  await expect(anita.getByText('🎉')).toHaveCount(0)

  await api(anita, 'creche_connect.api.delete_message', { doctype: 'CrecheConnect Thread', name: thread })
})
