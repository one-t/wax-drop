import { describe, expect, it } from 'vitest'
import { applyJobEvent, newSyncView, redownloadResult, remaining, startView, trackCounts, type JobEvent } from './sync'

const URL = 'https://www.youtube.com/playlist?list=PLBB231211A4F62143'
const out = (e: Record<string, unknown>): JobEvent => ({ kind: 'line', stream: 'stdout', line: JSON.stringify(e) })
const track = (id: string) => ({ video_id: id, title: `Title ${id}`, url: URL, label: 'TF2' })
const finished = (cancelled = false): JobEvent => ({ kind: 'finished', code: 0, cancelled, killed: false })

function run(events: JobEvent[]) {
  const v = newSyncView()
  startView(v)
  for (const e of events) applyJobEvent(v, e)
  return v
}

describe('sync view', () => {
  it('follows a sync with parallel tracks, a failure and the summary', () => {
    const v = newSyncView()
    startView(v)
    const steps: JobEvent[] = [
      out({ type: 'run_started', playlists: 1 }),
      out({ type: 'playlist_started', label: 'TF2', url: URL }),
      out({ type: 'playlist_enumerated', label: 'TF2', url: URL, found: 29, pending: 3 }),
      out({ type: 'track_started', ...track('a') }),
      out({ type: 'track_started', ...track('b') }),
    ]
    for (const e of steps) applyJobEvent(v, e)
    expect(v.playlist).toBe('TF2')
    expect(v.playlistsStarted).toBe(1)
    expect(v.tracks.map((t) => [t.video_id, t.status])).toEqual([
      ['a', 'downloading'],
      ['b', 'downloading'],
    ])
    expect(remaining(v)).toBe(3)
    expect(trackCounts(v)).toEqual({ done: 0, failed: 0, percent: 0 })

    applyJobEvent(v, out({ type: 'track_done', ...track('b'), path: '/m/b.mp3', seconds: 12 }))
    applyJobEvent(v, out({ type: 'track_failed', ...track('a'), message: 'Video unavailable' }))
    applyJobEvent(v, out({ type: 'track_started', ...track('c') }))
    applyJobEvent(v, out({ type: 'track_done', ...track('c'), path: '/m/c.mp3', seconds: 9 }))
    expect(v.tracks.map((t) => [t.video_id, t.status, t.message])).toEqual([
      ['a', 'failed', 'Video unavailable'],
      ['b', 'done', undefined],
      ['c', 'done', undefined],
    ])
    expect(remaining(v)).toBe(0)
    expect(trackCounts(v)).toEqual({ done: 2, failed: 1, percent: 100 })

    applyJobEvent(v, out({ type: 'run_finished', downloaded: 2, failed: 1, enumeration_errors: 0, cancelled: false }))
    applyJobEvent(v, finished())
    expect(v.running).toBe(false)
    expect(v.summary).toEqual({ downloaded: 2, failed: 1, enumeration_errors: 0, cancelled: false })
    expect(v.end?.code).toBe(0)
  })

  it('keeps tracks that were downloading at a cancel as stopped, not failed', () => {
    const v = run([
      out({ type: 'run_started', playlists: 1 }),
      out({ type: 'playlist_started', label: 'TF2', url: URL }),
      out({ type: 'playlist_enumerated', label: 'TF2', url: URL, found: 29, pending: 5 }),
      out({ type: 'track_started', ...track('a') }),
      out({ type: 'track_started', ...track('b') }),
      out({ type: 'run_finished', downloaded: 0, failed: 0, enumeration_errors: 0, cancelled: true }),
      finished(true),
    ])
    expect(v.summary?.cancelled).toBe(true)
    expect(v.tracks.map((t) => t.status)).toEqual(['stopped', 'stopped'])
    expect(remaining(v)).toBe(5)
  })

  it('records playlist errors and adds up pending over playlists', () => {
    const v = run([
      out({ type: 'run_started', playlists: 3 }),
      out({ type: 'playlist_started', label: 'One', url: URL }),
      out({ type: 'playlist_enumerated', label: 'One', url: URL, found: 4, pending: 2 }),
      out({ type: 'playlist_started', label: 'Gone', url: URL }),
      out({ type: 'playlist_error', label: 'Gone', url: URL, message: 'This playlist does not exist' }),
      out({ type: 'playlist_started', label: 'Two', url: URL }),
      out({ type: 'playlist_enumerated', label: 'Two', url: URL, found: 9, pending: 4 }),
    ])
    expect(v.playlists).toBe(3)
    expect(v.playlistsStarted).toBe(3)
    expect(v.playlist).toBe('Two')
    expect(v.pending).toBe(6)
    expect(v.playlistErrors).toEqual([{ label: 'Gone', message: 'This playlist does not exist' }])
  })

  it('puts stderr and non-JSON lines in the log, and an engine crash has no summary', () => {
    const v = run([
      { kind: 'line', stream: 'stderr', line: 'Playlist: TF2' },
      { kind: 'line', stream: 'stdout', line: 'not json' },
      { kind: 'finished', code: 1, cancelled: false, killed: false },
    ])
    expect(v.log).toEqual(['Playlist: TF2', 'not json'])
    expect(v.summary).toBeNull()
    expect(v.end?.code).toBe(1)
  })

  it('starts a fresh view for a job that was not started from the Sync screen', () => {
    const v = run([out({ type: 'track_started', ...track('a') }), finished()])
    // e.g. the tray's Sync now: the first line arrives while the view shows the last job.
    applyJobEvent(v, out({ type: 'run_started', playlists: 2 }))
    expect(v.running).toBe(true)
    expect(v.end).toBeNull()
    expect(v.tracks).toEqual([])
    expect(v.playlists).toBe(2)
  })

  it('reads the result of a re-download job from its --json output (task 6.5)', () => {
    const json = JSON.stringify({ video_id: 'a', url: URL, label: 'TF2', ok: true, path: '/m/TF2/a_x.mp3' }, null, 2)
    const v = newSyncView()
    startView(v, 'redownload')
    for (const line of json.split('\n')) applyJobEvent(v, { kind: 'line', stream: 'stdout', line })
    expect(redownloadResult(v)).toBeNull() // not finished yet
    applyJobEvent(v, finished())
    expect(v.command).toBe('redownload')
    expect(redownloadResult(v)).toMatchObject({ ok: true, path: '/m/TF2/a_x.mp3' })
  })

  it('a re-download that printed no JSON reports the engine error', () => {
    const v = newSyncView()
    startView(v, 'redownload')
    applyJobEvent(v, { kind: 'line', stream: 'stderr', line: 'Error: aaaaaaaaaaa is not a tracked video.' })
    applyJobEvent(v, { kind: 'finished', code: 1, cancelled: false, killed: false })
    expect(redownloadResult(v)).toEqual({ ok: false, message: 'aaaaaaaaaaa is not a tracked video.' })
    // A sync has no re-download result.
    expect(redownloadResult(run([finished()]))).toBeNull()
  })
})

describe('track counts', () => {
  it('counts finished tracks against the pending ones, and is 0% before any are known', () => {
    expect(trackCounts(newSyncView())).toEqual({ done: 0, failed: 0, percent: 0 })
    const v = run([
      out({ type: 'playlist_enumerated', label: 'TF2', url: URL, found: 9, pending: 3 }),
      out({ type: 'track_started', ...track('a') }),
      out({ type: 'track_done', ...track('a'), path: '/m/a.mp3', seconds: 1 }),
      out({ type: 'track_started', ...track('b') }),
    ])
    expect(trackCounts(v)).toEqual({ done: 1, failed: 0, percent: 33 })
  })
})
