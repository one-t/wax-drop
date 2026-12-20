// @vitest-environment jsdom
// Component test for the Track list (task 6.5): search filtering in the mounted screen.
import { flushSync, mount, tick, unmount } from 'svelte'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Track } from './library'
import { filterTracks } from './tracks'

const A = 'https://www.youtube.com/playlist?list=PLA'
const B = 'https://www.youtube.com/playlist?list=PLB'

const t = (url: string, id: string, title: string, artist: string, status: Track['status'] = 'downloaded'): Track => ({
  video_id: id,
  playlist_url: url,
  playlist_label: url === A ? 'House' : 'Techno',
  title,
  artist,
  status,
  downloaded_at: status === 'downloaded' ? '2026-12-19T17:35:43.205123+00:00' : null,
  path: status === 'downloaded' ? `/music/${id}.mp3` : null,
  last_error: null,
})

const TRACKS = [
  t(A, 'aaaaaaaaaa1', 'Strings of Life', 'Rhythim Is Rhythim'),
  t(A, 'aaaaaaaaaa2', 'Can You Feel It', 'Mr. Fingers'),
  t(A, 'aaaaaaaaaa3', 'Mystery of Love', 'Mr. Fingers', 'pending'),
  t(A, 'aaaaaaaaaa4', 'Rhythm Is a Dancer', 'Snap!', 'failed'),
  t(B, 'bbbbbbbbbb1', 'Finger Food', 'Someone Else'),
]

vi.mock('./engine', () => ({
  appInfo: async () => ({ os: 'macos', default_music_folder: '/music' }),
  revealFile: vi.fn(async () => {}),
  engineJson: async (args: string[]) => {
    if (args[0] === 'config')
      return {
        exists: true,
        playlists: [
          { url: A, label: 'House', max_tracks: 0 },
          { url: B, label: 'Techno', max_tracks: 0 },
        ],
      }
    if (args[0] === 'tracks') return TRACKS
    throw new Error(`unexpected engine call ${args}`)
  },
}))

vi.mock('./job.svelte', () => ({
  job: { command: 'sync', running: false, end: null, output: [], log: [] },
  startRedownload: vi.fn(),
}))

const { default: Tracks } = await import('./Tracks.svelte')

let app: ReturnType<typeof mount> | null = null
afterEach(() => {
  if (app) unmount(app)
  app = null
  document.body.innerHTML = ''
})

async function render() {
  app = mount(Tracks, { target: document.body, props: { refresh: 0 } })
  for (let i = 0; i < 20 && !document.querySelector('[data-track]'); i++) {
    await new Promise((r) => setTimeout(r, 5))
    flushSync()
  }
}

async function search(value: string) {
  const input = document.querySelector<HTMLInputElement>('[data-track-search]')!
  input.value = value
  input.dispatchEvent(new Event('input', { bubbles: true }))
  await tick()
  flushSync()
}

const rows = () => [...document.querySelectorAll('[data-track]')].map((r) => r.getAttribute('data-track'))
const count = () => document.querySelector('[data-track-count]')!.textContent!.replace(/\s+/g, ' ').trim()

describe('Track list', () => {
  it('filterTracks matches title or artist, ignoring case, and keeps all for an empty query', () => {
    expect(filterTracks(TRACKS, 'FINGER').map((x) => x.video_id)).toEqual(['aaaaaaaaaa2', 'aaaaaaaaaa3', 'bbbbbbbbbb1'])
    expect(filterTracks(TRACKS, '  ').length).toBe(TRACKS.length)
  })

  it('shows every track of the first playlist with status, date and actions', async () => {
    await render()
    expect(rows()).toEqual(['aaaaaaaaaa1', 'aaaaaaaaaa2', 'aaaaaaaaaa3', 'aaaaaaaaaa4'])
    expect(count()).toBe('4 tracks')
    const first = document.querySelector('[data-track="aaaaaaaaaa1"]')!.textContent!
    expect(first).toContain('Downloaded')
    expect(first).toContain('2026')
    expect(first).toContain('Show in Finder')
    expect(first).toContain('Re-download')
    // Not downloaded: no reveal or re-download.
    expect(document.querySelector('[data-track="aaaaaaaaaa3"] [data-reveal]')).toBeNull()
    expect(document.querySelector('[data-track="aaaaaaaaaa4"] [data-redownload]')).toBeNull()
  })

  it('filters by part of an artist name, case-insensitive, within the playlist', async () => {
    await render()
    await search('mr. FING')
    expect(rows()).toEqual(['aaaaaaaaaa2', 'aaaaaaaaaa3'])
    expect(count()).toBe('2 of 4 tracks')
  })

  it('filters by title and shows a message when nothing matches', async () => {
    await render()
    await search('rhythm')
    // "Rhythm Is a Dancer" by title; "Rhythim Is Rhythim" does not contain "rhythm".
    expect(rows()).toEqual(['aaaaaaaaaa4'])
    await search('zzz')
    expect(rows()).toEqual([])
    expect(document.querySelector('[data-no-match]')!.textContent).toContain('No track matches "zzz"')
    await search('')
    expect(rows().length).toBe(4)
  })

  it('searches the playlist picked in the list', async () => {
    await render()
    const select = document.querySelector<HTMLSelectElement>('[data-track-playlist]')!
    select.value = B
    select.dispatchEvent(new Event('change', { bubbles: true }))
    flushSync()
    await search('finger')
    expect(rows()).toEqual(['bbbbbbbbbb1'])
  })
})
