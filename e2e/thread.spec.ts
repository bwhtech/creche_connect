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
