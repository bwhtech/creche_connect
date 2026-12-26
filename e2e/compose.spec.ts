import { test, expect } from '@playwright/test'
import { api, as } from './helpers'

test.use(as('anita'))

test('the mobile compose bottom bar shows the place with its reach', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 740 })
  await page.goto('/c/new')
  await page.getByRole('button', { name: 'Choose audience' }).click()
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

test('a tag typed but not confirmed is kept when posting', async ({ page }) => {
  await page.goto('/c/new')
  await page.getByLabel('Topic').fill(`Tag on post ${Date.now()}`)
  await page.getByLabel('Search places').fill('Bodh Gaya')
  await page.getByLabel('Send to Bodh Gaya').click()
  await page.getByLabel('New tag').fill('budget')
  await page.getByRole('button', { name: 'Post', exact: true }).click()
  await page.waitForURL(/\/c\/threads\//)
  const name = page.url().split('/').pop()
  const { message: thread } = await (await page.request.get(`/api/method/creche_connect.api.get_thread?name=${name}`)).json()
  await api(page, 'creche_connect.api.delete_message', { doctype: 'CrecheConnect Thread', name })
  expect(thread.tags.length).toBe(1)
})

test('Post waits for an attachment to upload, and says why when it fails', async ({ page }) => {
  let release: () => void
  const held = new Promise<void>((r) => (release = r))
  await page.route('**/api/method/upload_file', async (route) => {
    await held
    await route.abort()
  })
  await page.goto('/c/new')
  await page.getByLabel('Topic').fill('Upload in progress')
  await page.locator('input[type=file][accept^="application/pdf"]').setInputFiles({ name: 'plan.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4\n%%EOF') })
  const post = page.getByRole('button', { name: 'Post', exact: true })
  await expect(post).toBeDisabled()
  release!()
  await expect(page.getByText('Could not upload plan.pdf')).toBeVisible()
  await expect(post).toBeDisabled()
  await page.locator('.ProseMirror').first().fill('')
  await expect(post).toBeEnabled()
})

for (const [device, width, height] of [['phone', 390, 740], ['desktop', 1280, 800]] as const)
  test(`a thread can be sent to people chosen by name on ${device}`, async ({ page, browser }) => {
    await page.setViewportSize({ width, height })
    await page.goto('/c/new')
    await page.getByLabel('Topic').fill(`By name ${Date.now()}`)
    if (device === 'phone') await page.getByRole('button', { name: 'Choose audience' }).click()
    await page.getByRole('radio', { name: 'By name' }).click()
    await page.getByLabel('Search people').fill('volunteer gaya')
    await page.getByRole('checkbox', { name: 'Gita Rani' }).click()
    await page.getByRole('checkbox', { name: 'Meena Devi' }).click()
    await page.getByRole('button', { name: 'Remove Gita Rani' }).click()
    if (device === 'phone') {
      await page.getByRole('button', { name: 'Done · 1 person' }).click()
      await expect(page.getByRole('button', { name: 'Meena Devi · 1 person' })).toBeVisible()
    } else await expect(page.getByText('Only this person and you.')).toBeVisible()
    await page.getByRole('button', { name: 'Post', exact: true }).click()
    await page.waitForURL(/\/c\/threads\//)
    const name = page.url().split('/').pop()
    const meena = await browser.newPage(as('meena'))
    await meena.goto(`/c/threads/${name}`)
    await meena.getByTitle('Who can see this').click()
    await expect(meena.getByRole('dialog', { name: 'Who can see this' }).getByRole('link', { name: 'Meena Devi' })).toBeVisible()
    await meena.close()
    await api(page, 'creche_connect.api.delete_message', { doctype: 'CrecheConnect Thread', name })
  })

test('switching between place and name keeps both choices, and asks for a person', async ({ page }) => {
  await page.goto('/c/new')
  await page.getByLabel('Topic').fill('Attendance register')
  await page.getByLabel('Search places').fill('Bodh Gaya')
  await page.getByLabel('Send to Bodh Gaya').click()
  await page.getByRole('radio', { name: 'By name' }).click()
  await page.getByRole('button', { name: 'Post', exact: true }).click()
  await expect(page.getByText('Pick at least one person')).toHaveCount(1)
  await expect(page.getByLabel('Search people')).toBeFocused()
  await page.getByRole('checkbox', { name: 'Meena Devi' }).click()
  await page.reload()
  await expect(page.getByRole('checkbox', { name: 'Meena Devi' })).toBeChecked()
  await page.getByRole('radio', { name: 'By place' }).click()
  await expect(page.getByRole('button', { name: 'Bodh Gaya · Block' })).toBeVisible()
})

test('on desktop, posting without a place says so once and moves to the picker', async ({ page }) => {
  await page.goto('/c/new')
  await page.getByLabel('Topic').fill('Attendance register')
  await page.getByRole('button', { name: 'Post', exact: true }).click()
  await expect(page.getByLabel('Search places')).toBeFocused()
  await expect(page.getByText('Pick at least one place')).toHaveCount(1)
})
