// @vitest-environment jsdom
// Fix cover art (task 6.8): progress while the job runs and the result (updated, already had art,
// failed). The real run on files with their art removed is checked in CI's existing-library smoke.
import { flushSync, mount, tick, unmount } from 'svelte'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { artProgress, artResult, artText } from './art'
import { applyJobEvent, newSyncView, startView, type SyncView } from './sync'

const line = (e: Record<string, unknown>) => ({ kind: 'line', stream: 'stdout', line: JSON.stringify({ ts: 'T', ...e }) }) as const
const done = (path: string, updated: boolean) => line({ type: 'item_done', path, video_id: path.slice(0, 11), updated })
const failed = (path: string, message: string) => line({ type: 'item_failed', path, video_id: path.slice(0, 11), message })
const finish = (code: number, cancelled = false) => ({ kind: 'finished', code, cancelled, killed: false }) as const

function run(events: Parameters<typeof applyJobEvent>[1][]): SyncView {
  const v = newSyncView()
  startView(v, 'fix-art')
  for (const e of events) applyJobEvent(v, e)
  return v
}

describe('fix-art job view', () => {
  it('shows progress as files are checked', () => {
    const v = run([line({ type: 'job_started', total: 40 })])
    expect(artProgress(v)).toBe('Checked 0 of 40 files…')
    applyJobEvent(v, done('/m/House/aaaaaaaaaaa_A.mp3', true))
    applyJobEvent(v, done('/m/House/bbbbbbbbbbb_B.mp3', false))
    expect(artProgress(v)).toBe('Checked 2 of 40 files…')
    expect(artResult(v)).toBeNull() // still running
  })

  it('reports 40 updated when 40 files lack art', () => {
    const paths = Array.from({ length: 40 }, (_, i) => `/m/House/${String(i).padStart(11, 'x')}_T.mp3`)
    const v = run([line({ type: 'job_started', total: 40 }), ...paths.map((p) => done(p, true))])
    applyJobEvent(v, line({ type: 'job_finished', updated: 40, failed: 0, cancelled: false }))
    applyJobEvent(v, finish(0))
    const r = artResult(v)!
    expect(r).toMatchObject({ checked: 40, updated: 40, failed: [], cancelled: false, error: '' })
    expect(artText(r)).toBe('Added cover art to 40 files.')
  })

  it('counts files that already had art and lists failures', () => {
    const v = run([
      line({ type: 'job_started', total: 3 }),
      done('/m/House/aaaaaaaaaaa_A.mp3', true),
      done('/m/House/bbbbbbbbbbb_B.mp3', false),
      failed('/m/House/ccccccccccc_C.mp3', 'HTTP Error 404: Not Found'),
      line({ type: 'job_finished', updated: 1, failed: 1, cancelled: false }),
      finish(4),
    ])
    const r = artResult(v)!
    expect(r.failed).toEqual([{ path: '/m/House/ccccccccccc_C.mp3', message: 'HTTP Error 404: Not Found' }])
    expect(artText(r)).toBe('Added cover art to 1 file. 1 file already had art. 1 file failed (listed in the error log).')
  })

  it('says so when there is nothing to check, when cancelled, and when the engine stopped early', () => {
    const empty = run([line({ type: 'job_started', total: 0 }), line({ type: 'job_finished', updated: 0, failed: 0, cancelled: false }), finish(0)])
    expect(artText(artResult(empty)!)).toBe('No downloaded MP3s to check yet.')
    const cancelled = run([
      line({ type: 'job_started', total: 5 }),
      done('/m/House/aaaaaaaaaaa_A.mp3', true),
      line({ type: 'job_finished', updated: 1, failed: 0, cancelled: true }),
      finish(0, true),
    ])
    expect(artText(artResult(cancelled)!)).toBe('Added cover art to 1 file. Stopped before the end.')
    const broken = run([{ kind: 'line', stream: 'stderr', line: 'Error: No playlists configured.' }, finish(1)])
    expect(artText(artResult(broken)!)).toBe('Cover art was not fixed. No playlists configured.')
  })

  it('ignores other jobs', () => {
    const v = newSyncView()
    startView(v, 'prune')
    applyJobEvent(v, finish(0))
    expect(artResult(v)).toBeNull()
  })
})

const jobState = vi.hoisted(() => {
  const state = { starts: 0, startFixArt: async () => {} }
  state.startFixArt = async () => {
    state.starts++
  }
  return state
})
vi.mock('./job.svelte', async () => {
  const { testJob } = await import('./test-job.svelte')
  return { job: testJob, startFixArt: () => jobState.startFixArt() }
})

const { default: FixArt } = await import('./FixArt.svelte')
const { testJob } = await import('./test-job.svelte')

describe('Fix cover art card', () => {
  let app: ReturnType<typeof mount> | null = null
  beforeEach(() => {
    jobState.starts = 0
    Object.assign(testJob, newSyncView())
  })
  afterEach(() => {
    if (app) unmount(app)
    app = null
    document.body.innerHTML = ''
  })

  it('starts the job, shows progress, then the result', async () => {
    const job = testJob
    app = mount(FixArt, { target: document.body })
    flushSync()
    document.querySelector<HTMLButtonElement>('[data-fix-art]')!.click()
    // What startFixArt does to the shared job, then the engine's events arrive.
    startView(job, 'fix-art')
    await tick()
    flushSync()
    expect(jobState.starts).toBe(1)
    applyJobEvent(job, line({ type: 'job_started', total: 2 }))
    applyJobEvent(job, done('/m/House/aaaaaaaaaaa_A.mp3', true))
    flushSync()
    expect(document.querySelector('[data-art-progress]')?.textContent).toBe('Checked 1 of 2 files…')
    expect(document.querySelector<HTMLButtonElement>('[data-fix-art]')!.disabled).toBe(true)
    applyJobEvent(job, failed('/m/House/bbbbbbbbbbb_B.mp3', 'not an MP3'))
    applyJobEvent(job, line({ type: 'job_finished', updated: 1, failed: 1, cancelled: false }))
    applyJobEvent(job, finish(4))
    flushSync()
    expect(document.querySelector('[data-art-progress]')).toBeNull()
    const result = document.querySelector('[data-art-result]')!.textContent!
    expect(result).toContain('Added cover art to 1 file. 1 file failed (listed in the error log).')
    expect(result).toContain('bbbbbbbbbbb_B.mp3: not an MP3')
    expect(document.querySelector<HTMLButtonElement>('[data-fix-art]')!.disabled).toBe(false)
  })

  it('does not show another job as its own', () => {
    const job = testJob
    startView(job, 'fix-art')
    applyJobEvent(job, finish(0))
    app = mount(FixArt, { target: document.body })
    flushSync()
    expect(document.querySelector('[data-art-result]')).toBeNull()
  })
})
