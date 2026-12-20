// @vitest-environment jsdom
// Component test for first-run setup's welcome step (task 6.1, #19): one line about the
// unsigned-app warning with a link to the how-to-open steps, and no steps inside the app.
import { flushSync, mount, unmount } from 'svelte'
import { afterEach, expect, it, vi } from 'vitest'
import { openGuide } from './engine'

vi.mock('./engine', () => ({
  appInfo: async () => ({ os: 'macos', default_music_folder: '/music' }),
  engineDo: vi.fn(async () => ''),
  engineJson: async (args: string[]) => {
    if (args[0] === 'config') return { exists: false, playlists: [], output_dir: '/music' }
    if (args[0] === 'schedule') return { installed: false, active: false, hour: null }
    throw new Error(`unexpected engine call ${args}`)
  },
  makeFolder: vi.fn(async () => {}),
  openGuide: vi.fn(async () => {}),
  pickFolder: vi.fn(async () => null),
  probePlaylist: vi.fn(),
  saveSettings: vi.fn(async () => {}),
}))

const { default: Setup } = await import('./Setup.svelte')

let app: ReturnType<typeof mount> | null = null
afterEach(() => {
  if (app) unmount(app)
  app = null
  document.body.innerHTML = ''
})

async function render() {
  const settings = { launch_at_login: false, daily_sync: true, sync_hour: 3, setup_done: false }
  app = mount(Setup, { target: document.body, props: { settings: settings as never, onDone: () => {} } })
  for (let i = 0; i < 20 && !document.querySelector('[data-setup-step]'); i++) {
    await new Promise((r) => setTimeout(r, 5))
    flushSync()
  }
}

it('welcome step says the warning is expected in one line and links the guide', async () => {
  await render()
  const card = document.querySelector('[data-setup-step="welcome"]')!
  const note = card.querySelector('[data-unsigned-note]')!.textContent!.replace(/\s+/g, ' ').trim()
  expect(note).toBe("If your Mac or PC warned you about this app, that's expected; see the guide.")
  expect(card.textContent).not.toContain('Open Anyway')
  expect(card.textContent).not.toContain('Run anyway')
  expect(card.querySelectorAll('ol')).toHaveLength(0)
})

it('the guide link opens the how-to-open steps', async () => {
  await render()
  document.querySelector<HTMLButtonElement>('[data-open-guide]')!.click()
  expect(openGuide).toHaveBeenCalledTimes(1)
})
