import { test, expect } from '@playwright/test'
import { api, as } from './helpers'

const topic = `Bodh Gaya creche visit ${Date.now()}`
let threadUrl = ''

test.describe.serial('a thread reaches its audience', () => {
  test.describe(() => {
    test.use(as('anita'))
    test('admin starts a thread for Bodh Gaya', async ({ page }) => {
      await page.goto('/c/new')
      await page.getByLabel('Topic').fill(topic)
      await page.locator('.ProseMirror').first().fill('Please share the attendance register before Friday.')
      await page.getByLabel('Search places').fill('Bodh Gaya')
      await page.getByLabel('Send to Bodh Gaya').click()
      await page.getByRole('button', { name: 'Post', exact: true }).click()
      await page.waitForURL(/\/c\/threads\//)
      threadUrl = page.url()
      await expect(page.getByRole('heading', { name: topic })).toBeVisible()
    })
  })

  test.describe(() => {
    test.use({ ...as('meena'), serviceWorkers: 'block' })
    test('volunteer in Bodh Gaya sees it and replies', async ({ page }) => {
      let releaseDetails!: () => void
      const detailsPaused = new Promise<void>((resolve) => (releaseDetails = resolve))
      await page.route('**/api/method/creche_connect.api.get_thread?*', async (route) => {
        await detailsPaused
        await route.continue()
      })
      let releaseEditor!: () => void
      const editorPaused = new Promise<void>((resolve) => (releaseEditor = resolve))
      await page.route('**/RichEditor-*.js', async (route) => {
        await editorPaused
        await route.continue()
      })

      await page.goto('/c/')
      await page.getByText(topic).click()
      const heading = page.getByRole('heading', { name: topic })
      const layout = () => heading.evaluate((el) => ({
        x: el.getBoundingClientRect().x,
        y: el.getBoundingClientRect().y,
        bodyY: el.parentElement!.querySelector('.rich')!.getBoundingClientRect().y,
        viewportHeight: el.closest('.overflow-y-auto')!.clientHeight,
      }))
      const previewLayout = await layout()
      releaseDetails()

      await expect(page.getByRole('button', { name: 'Thread actions' })).toBeVisible()
      const loadingEditorLayout = await layout()
      releaseEditor()
      await expect(page.locator('.ProseMirror').last()).toBeVisible()
      expect(loadingEditorLayout).toEqual(previewLayout)
      expect(await layout()).toEqual(previewLayout)
      await page.locator('.ProseMirror').last().fill('Register shared with the block office.')
      await page.keyboard.press('Control+Enter')
      await expect(page.getByText('1 reply')).toBeVisible()
    })
  })

  test.describe(() => {
    test.use({ ...as('anita'), serviceWorkers: 'block' })
    test('admin sees the reply, then deletes the thread', async ({ page }) => {
      await page.setViewportSize({ width: 390, height: 600 })
      let releaseDetails!: () => void
      const detailsPaused = new Promise<void>((resolve) => (releaseDetails = resolve))
      await page.route('**/api/method/creche_connect.api.get_thread?*', async (route) => {
        await detailsPaused
        await route.continue()
      })

      await page.goto('/c/')
      await page.getByText(topic).click()
      await expect(page.getByTestId('thread-loading-skeleton')).toBeVisible()
      releaseDetails()
      await expect(page.getByText('Register shared with the block office.')).toBeVisible()
      await expect(page.getByText('New', { exact: true })).toBeInViewport()
      await api(page, 'creche_connect.api.delete_message', {
        doctype: 'CrecheConnect Thread',
        name: threadUrl.split('/').pop(),
      })
    })
  })
})

test.describe('replying on a slow connection', () => {
  test.use({ ...as('anita'), serviceWorkers: 'block' })

  test('text typed while a reply is sending is kept', async ({ page }) => {
    await page.goto('/c/')
    const { name } = await api(page, 'creche_connect.api.create_thread', { title: `Slow reply ${Date.now()}`, content: '', places: ['BR-GAY-BDG'] })
    await page.goto(`/c/threads/${name}`)
    await page.route('**/api/method/creche_connect.api.add_reply', async (route) => {
      await new Promise((r) => setTimeout(r, 1500))
      await route.continue()
    })
    const box = page.locator('.ProseMirror').last()
    await box.click()
    await box.fill('First reply')
    await page.getByRole('button', { name: 'Send reply' }).click()
    await expect(box).toHaveText('')
    await box.fill('Second thought')
    await expect(page.getByText('First reply')).toBeVisible()
    await expect(box).toHaveText('Second thought')
    await api(page, 'creche_connect.api.delete_message', { doctype: 'CrecheConnect Thread', name })
  })
})

test.describe('replying while editing', () => {
  test.use(as('anita'))

  test('Reply moves the cursor to the reply box, not the post being edited', async ({ page }) => {
    await page.goto('/c/')
    const { name } = await api(page, 'creche_connect.api.create_thread', { title: `Edit then reply ${Date.now()}`, content: '<p>Original</p>', places: ['BR-GAY-BDG'] })
    await page.goto(`/c/threads/${name}`)
    await page.getByRole('button', { name: 'Thread actions' }).click()
    await page.getByRole('menuitem', { name: 'Edit' }).click()
    await page.getByRole('button', { name: 'Reply', exact: true }).click()
    await expect(page.locator('.ProseMirror').last()).toBeFocused()
    await api(page, 'creche_connect.api.delete_message', { doctype: 'CrecheConnect Thread', name })
  })
})

test.describe('photos in a thread', () => {
  test.use({ ...as('anita'), serviceWorkers: 'block' })

  test('a photo opens and closes from the keyboard', async ({ page }) => {
    await page.route('**/api/method/creche_connect.api.get_thread?*', async (route) => {
      const response = await route.fetch()
      const json = await response.json()
      json.message.body = '<p>Today</p><img src="/assets/creche_connect/logo-small.png">'
      await route.fulfill({ response, json })
    })
    await page.goto('/c/threads/1')
    const photo = page.getByRole('button', { name: 'Open photo' })
    await photo.press('Space')
    await expect(page.getByRole('button', { name: 'Close' })).toBeFocused()
    await page.keyboard.press('Escape')
    await expect(photo).toBeFocused()
  })
})
