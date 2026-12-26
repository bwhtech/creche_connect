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

test.describe('documents in a thread', () => {
  test.use(as('anita'))
  test('PDF, Word and Excel files open for a reader', async ({ page, browser }) => {
    const types = {
      'visit plan.pdf': 'application/pdf',
      'visit plan.doc': 'application/msword',
      'visit plan.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      'stock & kits.xls': 'application/vnd.ms-excel',
      'stock & kits.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    }
    await page.goto('/c/new')
    await page.getByLabel('Topic').fill(`Documents ${Date.now()}`)
    await page.getByLabel('Search places').fill('Bodh Gaya')
    await page.getByLabel('Send to Bodh Gaya').click()
    const picker = page.locator('input[type=file][accept^="application/pdf"]')
    const pdf = await page.pdf()
    for (const [name, mimeType] of Object.entries(types)) {
      await picker.setInputFiles({ name, mimeType, buffer: mimeType.endsWith('pdf') ? pdf : Buffer.from(`${name} ${Date.now()}`) })
      await expect(page.locator('.ProseMirror a', { hasText: name }).first()).toBeVisible()
    }
    await page.getByRole('button', { name: 'Post', exact: true }).click()
    await page.waitForURL(/\/c\/threads\//)
    const url = page.url()

    const reader = await browser.newContext(as('meena'))
    const theirs = await reader.newPage()
    await theirs.goto(url)
    const links = theirs.locator('.rich a')
    await expect(links).toHaveText(Object.keys(types))
    const statuses = []
    for (const link of await links.all()) statuses.push((await reader.request.get(await link.evaluate((a: HTMLAnchorElement) => a.href))).status())
    await reader.close()

    await api(page, 'creche_connect.api.delete_message', { doctype: 'CrecheConnect Thread', name: url.split('/').pop() })
    expect(statuses).toEqual([200, 200, 200, 200, 200])
  })

  test('a file dropped while editing must finish uploading before Save', async ({ page }) => {
    await page.goto('/c/new')
    await page.getByLabel('Topic').fill(`Edit with a file ${Date.now()}`)
    await page.locator('.ProseMirror').first().fill('Stock sheet for January.')
    await page.getByLabel('Search places').fill('Bodh Gaya')
    await page.getByLabel('Send to Bodh Gaya').click()
    await page.getByRole('button', { name: 'Post', exact: true }).click()
    await page.waitForURL(/\/c\/threads\//)

    let release: () => void
    const held = new Promise<void>((r) => (release = r))
    await page.route('**/api/method/upload_file', async (route) => {
      await held
      await route.continue()
    })
    await page.getByRole('button', { name: 'Thread actions' }).click()
    await page.getByRole('menuitem', { name: 'Edit' }).click()
    const editor = page.locator('.ProseMirror').first()
    await expect(editor).toContainText('Stock sheet for January.')
    const files = await page.evaluateHandle(() => {
      const data = new DataTransfer()
      data.items.add(new File([`stock ${Date.now()}`], 'stock.xlsx'))
      return data
    })
    const box = (await editor.boundingBox())!
    await editor.dispatchEvent('drop', { dataTransfer: files, clientX: box.x + 20, clientY: box.y + 15 })
    const save = page.getByRole('button', { name: 'Save', exact: true }).filter({ hasText: 'Save' })
    await expect(editor.getByText('stock.xlsx')).toBeVisible()
    await expect(save).toBeDisabled()
    release!()
    await expect(save).toBeEnabled()
    await save.click()
    const link = page.locator('.rich a[data-attachment]')
    await expect(link).toHaveAttribute('href', /\/private\/files\/stock.*\.xlsx/)

    await api(page, 'creche_connect.api.delete_message', { doctype: 'CrecheConnect Thread', name: page.url().split('/').pop() })
  })
})
