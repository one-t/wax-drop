// @vitest-environment jsdom
// Prune screen (task 6.7): orphan list, selection, one confirmation with the count, and only the
// selected files go to the engine. The real deletion is checked in CI's existing-library smoke.
import { flushSync, mount, tick, unmount } from 'svelte'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { OrphanList } from './prune'
import { confirmText, pruneArgs, pruneResult, resultText } from './prune'
import { applyJobEvent, newSyncView, startView } from './sync'

const A = 'https://www.youtube.com/playlist?list=PLA'
const B = 'https://www.youtube.com/playlist?list=PLB'
const o = (url: string, id: string) => ({
  video_id: id,
  playlist_url: url,
  playlist_label: url === A ? 'House' : 'Techno',
  path: `/music/${url === A ? 'House' : 'Techno'}/${id}_Song ${id}.mp3`,
})
const LIST: OrphanList = { orphans: [o(A, 'aaaaaaaaaaa'), o(A, 'bbbbbbbbbbb'), o(B, 'ccccccccccc')], errors: [] }

const calls: string[][] = []
vi.mock('./engine', () => ({
  engineJson: async (args: string[]) => {
    calls.push(args)
    if (args[0] === 'config') return { exists: true, playlists: [{ url: A, label: 'House', max_tracks: 0 }] }
    if (args[0] === 'prune') return structuredClone(LIST)
    throw new Error(`unexpected engine call ${args}`)
  },
}))

const jobState = vi.hoisted(() => {
  const started: string[][] = []
  return { job: {} as Record<string, unknown>, started, startPrune: async (args: string[]) => void started.push(args) }
})
vi.mock('./job.svelte', () => jobState)

const { default: PruneScreen } = await import('./Prune.svelte')

let app: ReturnType<typeof mount> | null = null
beforeEach(() => {
  calls.length = 0
  jobState.started.length = 0
  Object.assign(jobState.job, newSyncView())
})
afterEach(() => {
  if (app) unmount(app)
  app = null
  document.body.innerHTML = ''
})

async function settle(sel: string) {
  for (let i = 0; i < 20 && !document.querySelector(sel); i++) {
    await new Promise((r) => setTimeout(r, 5))
    flushSync()
  }
}
async function click(sel: string) {
  document.querySelector<HTMLElement>(sel)!.click()
  await tick()
  flushSync()
}

describe('Prune screen', () => {
  it('lists orphans, asks once with the count, and deletes only the selected ones', async () => {
    app = mount(PruneScreen, { target: document.body, props: { shown: true } })
    await settle('[data-orphan]')
    expect(calls).toContainEqual(['prune', '--list', '--json'])
    expect([...document.querySelectorAll('[data-orphan]')].map((r) => r.getAttribute('data-orphan'))).toEqual([
      'aaaaaaaaaaa',
      'bbbbbbbbbbb',
      'ccccccccccc',
    ])
    expect(document.body.textContent).toContain('aaaaaaaaaaa_Song aaaaaaaaaaa.mp3')
    expect(document.querySelector<HTMLButtonElement>('[data-prune-delete]')!.disabled).toBe(true)

    await click('[data-orphan="aaaaaaaaaaa"] input')
    await click('[data-orphan="ccccccccccc"] input')
    expect(document.querySelector('[data-prune-delete]')!.textContent).toContain('Delete selected (2)')
    await click('[data-prune-delete]')
    expect(jobState.started).toEqual([]) // nothing deleted before the confirmation
    expect(document.querySelector('[data-prune-confirm]')!.textContent).toContain('Delete 2 files from your music folder?')

    await click('[data-confirm-prune]')
    expect(jobState.started).toEqual([['prune', '--ids', 'aaaaaaaaaaa,ccccccccccc', '--events']])
  })

  it('keeping them deletes nothing', async () => {
    app = mount(PruneScreen, { target: document.body, props: { shown: true } })
    await settle('[data-orphan]')
    await click('[data-orphan="bbbbbbbbbbb"] input')
    await click('[data-prune-delete]')
    await click('[data-prune-confirm] button:not([data-confirm-prune])')
    expect(document.querySelector('[data-prune-confirm]')).toBeNull()
    expect(jobState.started).toEqual([])
  })

  it('does not ask YouTube until the screen is shown', async () => {
    app = mount(PruneScreen, { target: document.body, props: { shown: false } })
    await new Promise((r) => setTimeout(r, 30))
    expect(calls).toEqual([])
  })
})

describe('prune logic', () => {
  it('a video orphaned in two playlists is deleted from both, and counted twice', () => {
    const orphans = [o(A, 'aaaaaaaaaaa'), o(B, 'aaaaaaaaaaa'), o(B, 'ccccccccccc')]
    expect(pruneArgs(orphans, new Set(['aaaaaaaaaaa']))).toEqual(['prune', '--ids', 'aaaaaaaaaaa', '--events'])
    expect(pruneArgs(orphans, new Set(['zzzzzzzzzzz']))).toBeNull()
    expect(confirmText(1)).toBe("Delete 1 file from your music folder? This can't be undone.")
  })

  it('reads the result from the job events', () => {
    const v = newSyncView()
    startView(v, 'prune')
    const line = (e: object) => applyJobEvent(v, { kind: 'line', stream: 'stdout', line: JSON.stringify(e) })
    line({ type: 'job_started' })
    line({ type: 'item_done', video_id: 'a', path: '/m/a.mp3', url: A })
    line({ type: 'item_failed', video_id: 'b', path: '/m/b.mp3', url: A, message: 'Permission denied' })
    line({ type: 'playlist_error', url: B, label: 'Techno', message: 'offline' })
    expect(pruneResult(v)).toBeNull() // still running
    line({ type: 'job_finished', deleted: 1, failed: 2, cancelled: false })
    applyJobEvent(v, { kind: 'finished', code: 1, cancelled: false, killed: false })
    const r = pruneResult(v)!
    expect(r).toMatchObject({ deleted: 1, failed: [{ path: '/m/b.mp3', message: 'Permission denied' }], unchecked: ['Techno'] })
    expect(resultText(r)).toBe('Deleted 1 file. 1 file could not be deleted. YouTube could not be reached for Techno; its files were kept.')
  })

  it('says nothing was deleted when the engine stopped before reporting', () => {
    const v = newSyncView()
    startView(v, 'prune')
    applyJobEvent(v, { kind: 'line', stream: 'stderr', line: 'Error: Another job is running.' })
    applyJobEvent(v, { kind: 'finished', code: 3, cancelled: false, killed: false })
    expect(resultText(pruneResult(v)!)).toBe('Nothing was deleted. Another job is running.')
  })
})
