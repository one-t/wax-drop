// @vitest-environment jsdom
// Settings screen (task 6.9): each value goes to the engine (`config set`, i.e. config.toml) or to
// app.json (`saveSettings`); a new music folder asks to move or leave the playlist folders and
// reminds about DJay Pro. CI's existing-library smoke checks the files themselves on macOS/Windows.
import { flushSync, mount, unmount } from 'svelte'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { engineDo, saveSettings } from './engine'
import { testJob } from './test-job.svelte'

const stored = { daily_sync: true, sync_hour: 5, launch_at_login: true, last_scheduled_run: 1766000000, setup_done: true }

vi.mock('./job.svelte', () => ({ job: testJob }))
vi.mock('@tauri-apps/api/app', () => ({ getVersion: async () => '0.1.0' }))
vi.mock('@tauri-apps/api/core', () => ({
  invoke: async (cmd: string) => {
    if (cmd !== 'engine_doctor') throw new Error(`unexpected ${cmd}`)
    return JSON.stringify({
      ok: true,
      tools: { 'yt-dlp': { found: true, version: '2026.12.12' }, ffmpeg: { found: false, version: null } },
    })
  },
}))
vi.mock('./engine', () => ({
  appInfo: async () => ({ os: 'macos', default_music_folder: '/music' }),
  engineDo: vi.fn(async (args: string[]) =>
    // (Windows ends lines with \r\n.)
    args.includes('--move') ? 'Moved 2 playlist folder(s) to /new\r\noutput_dir = /new' : 'ok',
  ),
  engineJson: async (args: string[]) => {
    if (args.join(' ') === 'config show --json')
      return { exists: true, output_dir: '/old', workers: 3, download_delay_seconds: 0, playlists: [] }
    throw new Error(`unexpected engine call ${args}`)
  },
  getSettings: vi.fn(async () => ({ ...stored })),
  makeFolder: vi.fn(async () => {}),
  pickFolder: vi.fn(async () => null),
  saveSettings: vi.fn(async () => {}),
}))

const { default: Settings } = await import('./Settings.svelte')

let app: ReturnType<typeof mount> | null = null
beforeEach(() => {
  vi.mocked(engineDo).mockClear()
  vi.mocked(saveSettings).mockClear()
  testJob.running = false
})
afterEach(() => {
  if (app) unmount(app)
  app = null
  document.body.innerHTML = ''
})

const $ = <T extends Element = HTMLElement>(sel: string) => document.querySelector<T>(sel)
const text = (sel: string) => ($(sel)?.textContent ?? '').replace(/\s+/g, ' ').trim()

async function until(check: () => unknown) {
  for (let i = 0; i < 50 && !check(); i++) {
    await new Promise((r) => setTimeout(r, 5))
    flushSync()
  }
  expect(check()).toBeTruthy()
}

async function render() {
  app = mount(Settings, { target: document.body, props: { shown: true } })
  await until(() => $<HTMLInputElement>('[data-settings-folder]')?.value === '/old' && $('[data-tool-version]'))
}

function set(sel: string, value: string | boolean) {
  const el = $<HTMLInputElement>(sel)!
  if (typeof value === 'boolean') {
    el.checked = value
    el.dispatchEvent(new Event('change', { bubbles: true }))
  } else {
    el.value = value
    el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }))
  }
  flushSync()
}

it('shows the saved values, the app version and each tool version', async () => {
  await render()
  expect($<HTMLInputElement>('[data-settings-workers]')!.value).toBe('3')
  expect($<HTMLInputElement>('[data-settings-daily]')!.checked).toBe(true)
  expect($<HTMLSelectElement>('[data-settings-hour]')!.value).toBe('5')
  expect(text('[data-settings-hour] option:checked')).toBe('05:00')
  expect($<HTMLInputElement>('[data-settings-login]')!.checked).toBe(true)
  await until(() => text('[data-app-version]') === '0.1.0')
  expect(text('[data-tool-version="yt-dlp"]')).toBe('yt-dlp: 2026.12.12')
  expect(text('[data-tool-version="ffmpeg"]')).toBe('ffmpeg: not found')
})

it('a new music folder asks to move or leave, with the DJay Pro reminder, then moves', async () => {
  await render()
  expect($<HTMLButtonElement>('[data-change-folder]')!.disabled).toBe(true) // unchanged
  set('[data-settings-folder]', '/new')
  $<HTMLButtonElement>('[data-change-folder]')!.click()
  flushSync()
  expect(text('[data-move-prompt]')).toContain('Move your playlist folders from /old to /new, or leave them')
  expect(text('[data-djay-reminder]')).toContain('Add Folder and select /new')
  expect(engineDo).not.toHaveBeenCalled() // nothing changes before the answer
  $<HTMLButtonElement>('[data-move="move"]')!.click()
  await until(() => $('[data-folder-result]'))
  expect(engineDo).toHaveBeenCalledWith(['config', 'set', 'output_dir', '/new', '--move'])
  expect(text('[data-folder-result]')).toBe('Moved 2 playlist folder(s) to /new.')
  expect($('[data-move-prompt]')).toBeNull()
})

it('leaving the folders only changes the setting', async () => {
  await render()
  set('[data-settings-folder]', '/new')
  $<HTMLButtonElement>('[data-change-folder]')!.click()
  flushSync()
  $<HTMLButtonElement>('[data-move="leave"]')!.click()
  await until(() => $('[data-folder-result]'))
  expect(engineDo).toHaveBeenCalledWith(['config', 'set', 'output_dir', '/new'])
  expect(text('[data-folder-result]')).toBe('Music folder is now /new. Your playlist folders stayed in /old.')
})

it('the folder cannot be changed while a job runs', async () => {
  testJob.running = true
  await render()
  set('[data-settings-folder]', '/new')
  expect($<HTMLButtonElement>('[data-change-folder]')!.disabled).toBe(true)
})

it('Save sends workers and delay to the engine and the rest to app.json', async () => {
  await render()
  set('[data-settings-workers]', '2')
  set('[data-settings-delay]', '1.5')
  set('[data-settings-daily]', false)
  set('[data-settings-hour]', '22')
  set('[data-settings-login]', false)
  $<HTMLButtonElement>('[data-save-settings]')!.click()
  await until(() => $('[data-settings-saved]'))
  expect(engineDo).toHaveBeenCalledWith(['config', 'set', 'workers', '2'])
  expect(engineDo).toHaveBeenCalledWith(['config', 'set', 'download_delay_seconds', '1.5'])
  expect(saveSettings).toHaveBeenCalledWith({
    ...stored,
    daily_sync: false,
    sync_hour: 22,
    launch_at_login: false,
  })
})

it('Save leaves unchanged engine settings alone', async () => {
  await render()
  set('[data-settings-login]', false)
  $<HTMLButtonElement>('[data-save-settings]')!.click()
  await until(() => $('[data-settings-saved]'))
  expect(engineDo).not.toHaveBeenCalled()
  expect(saveSettings).toHaveBeenCalledWith({ ...stored, launch_at_login: false })
})
