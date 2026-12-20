// @vitest-environment jsdom
// Component test for the Logs screen (task 6.6): both logs, live lines during a sync, errors only.
import { flushSync, mount, tick, unmount } from 'svelte'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Logs } from './logs'
import { errorEntries, syncLines } from './logs'
import { newSyncView, type SyncView } from './sync'

const LOGS: Logs = {
  sync: ['--- Sync started 2026-12-20T06:00:00+00:00 ---', 'Playlist: House', '  ✓ Strings of Life (12s)', '  ✗ Broken Tune'],
  errors: [
    { time: '2026-12-20T06:00:30+00:00', track: 'bad00000000', title: 'Broken Tune', message: 'Video unavailable' },
    { time: '2026-12-20T06:01:00+00:00', track: 'yt-dlp update', title: null, message: 'rate limit exceeded' },
  ],
}

const calls: string[][] = []
vi.mock('./engine', () => ({
  engineJson: async (args: string[]) => {
    calls.push(args)
    if (args[0] === 'logs') return structuredClone(LOGS)
    throw new Error(`unexpected engine call ${args}`)
  },
}))

const jobState = vi.hoisted(() => ({ job: {} as SyncView }))
vi.mock('./job.svelte', () => jobState)

const { default: LogsScreen } = await import('./Logs.svelte')

let app: ReturnType<typeof mount> | null = null
beforeEach(() => {
  calls.length = 0
  Object.assign(jobState.job, newSyncView())
})
afterEach(() => {
  if (app) unmount(app)
  app = null
  document.body.innerHTML = ''
})

async function render() {
  app = mount(LogsScreen, { target: document.body, props: { shown: true } })
  for (let i = 0; i < 20 && !document.querySelector('[data-errors-only]'); i++) {
    await new Promise((r) => setTimeout(r, 5))
    flushSync()
  }
}

const syncText = () => document.querySelector('[data-sync-log-lines]')?.textContent ?? null
const entries = () => [...document.querySelectorAll('[data-error-entry]')].map((r) => r.textContent!.replace(/\s+/g, ' ').trim())

describe('Logs', () => {
  it('shows the sync log and the error log, newest last', async () => {
    await render()
    expect(calls[0]).toEqual(['logs', '--json', '-n', '500'])
    expect(syncText()!.split('\n')).toEqual(LOGS.sync)
    expect(entries()).toHaveLength(2)
    expect(entries()[0]).toContain('Broken Tune')
    expect(entries()[0]).toContain('Video unavailable')
    expect(entries()[1]).toContain('yt-dlp update')
  })

  it('errors only hides the sync log and keeps each error with its time and track', async () => {
    await render()
    const box = document.querySelector<HTMLInputElement>('[data-errors-only]')!
    box.click()
    await tick()
    flushSync()
    expect(syncText()).toBeNull()
    expect(document.querySelector('h2')!.textContent).toBe('Errors')
    const [first] = entries()
    expect(first).toMatch(/2026/) // the time, in the local format
    expect(first).toContain('Broken Tune')
    expect(first).toContain('Video unavailable')
    box.click()
    await tick()
    flushSync()
    expect(syncText()).not.toBeNull()
  })

  it('adds the running sync lines and failed tracks live', async () => {
    Object.assign(jobState.job, { running: true, command: 'sync', log: ['Playlist: Techno'] })
    await render()
    expect(document.querySelector('[data-logs-live]')).not.toBeNull()
    expect(syncText()!.split('\n').slice(-1)).toEqual(['Playlist: Techno'])
    jobState.job.log.push('  ✗ Lost Track')
    jobState.job.tracks.push({ video_id: 'lost0000000', title: 'Lost Track', label: 'Techno', status: 'failed', message: 'Private video' })
    // The mocked job is a plain object, not reactive: re-mount to see the new state.
    unmount(app!)
    await render()
    expect(syncText()!.split('\n').slice(-2)).toEqual(['Playlist: Techno', '  ✗ Lost Track'])
    expect(entries()[2]).toContain('Now')
    expect(entries()[2]).toContain('Lost Track')
    expect(entries()[2]).toContain('Private video')
  })

  it('does not show the running sync twice when the log was read during it', () => {
    const job = { ...newSyncView(), running: true, log: ['Playlist: House', '  ✗ Lost'] }
    job.tracks = [{ video_id: 'lost0000000', title: 'Lost', label: 'House', status: 'failed', message: 'Private video' }]
    const read: Logs = {
      sync: ['old line', '--- Sync started 2026-12-20T06:00:00+00:00 ---', 'Playlist: House'],
      errors: [{ time: '2026-12-20T06:00:30+00:00', track: 'lost0000000', title: 'Lost', message: 'Private video' }],
    }
    expect(syncLines(read, job, true)).toEqual(['old line', '--- Sync started 2026-12-20T06:00:00+00:00 ---', 'Playlist: House', '  ✗ Lost'])
    // Read before the sync started: the last header is an older sync's, nothing is cut.
    expect(syncLines(read, job, false)).toEqual([...read.sync, ...job.log])
    expect(errorEntries(read, job)).toEqual(read.errors)
    expect(syncLines(read, { ...job, running: false })).toEqual(read.sync)
  })

  it('shows empty states', async () => {
    LOGS.sync.length = 0
    LOGS.errors.length = 0
    await render()
    expect(document.querySelector('[data-sync-log-empty]')).not.toBeNull()
    expect(document.querySelector('[data-error-log-empty]')).not.toBeNull()
  })
})
