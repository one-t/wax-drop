import { describe, expect, it } from 'vitest'
import { failedByPlaylist, retryAllCommands, retryCommands, runRetry, trackKey, type Track } from './library'

const A = 'https://www.youtube.com/playlist?list=PLA'
const B = 'https://www.youtube.com/playlist?list=PLB'

const t = (url: string, id: string, status: Track['status'] = 'failed'): Track => ({
  video_id: id,
  playlist_url: url,
  playlist_label: url === A ? 'House' : 'Techno',
  title: `Title ${id}`,
  artist: 'Artist',
  status,
  downloaded_at: null,
  path: null,
  last_error: status === 'failed' ? 'Video unavailable' : null,
})

const tracks = [t(A, 'a1'), t(A, 'a2', 'downloaded'), t(A, 'a3'), t(B, 'a1'), t(B, 'b2'), t(B, 'b3', 'pending')]

describe('library', () => {
  it('lists only failed tracks, grouped by playlist', () => {
    const groups = failedByPlaylist(tracks)
    expect(groups.map((g) => [g.label, g.tracks.map((x) => x.video_id)])).toEqual([
      ['House', ['a1', 'a3']],
      ['Techno', ['a1', 'b2']],
    ])
  })

  it('retries only the selected tracks, per playlist', () => {
    const selected = new Set([trackKey(t(A, 'a1')), trackKey(t(B, 'b2'))])
    expect(retryCommands(tracks, selected)).toEqual([
      ['retry', '--url', A, '--ids', 'a1', '--json'],
      ['retry', '--url', B, '--ids', 'b2', '--json'],
    ])
  })

  it('keeps the same video in another playlist out of the selection', () => {
    const selected = new Set([trackKey(t(A, 'a1')), trackKey(t(A, 'a3'))])
    expect(retryCommands(tracks, selected)).toEqual([['retry', '--url', A, '--ids', 'a1,a3', '--json']])
  })

  it('retry all covers every listed failed track and nothing else', () => {
    expect(retryAllCommands(tracks)).toEqual([
      ['retry', '--url', A, '--ids', 'a1,a3', '--json'],
      ['retry', '--url', B, '--ids', 'a1,b2', '--json'],
    ])
  })

  it('returns the notice only after the list has reloaded', async () => {
    const order: string[] = []
    const run = async (args: string[]) => {
      order.push(`run ${args[2]}`)
      return { reset: 1 }
    }
    const reload = async () => {
      await new Promise((r) => setTimeout(r, 20))
      order.push('reloaded')
    }
    const notice = await runRetry(retryAllCommands(tracks), run, reload)
    order.push('notice')
    expect(notice).toBe('2 tracks will download on the next sync.')
    expect(order).toEqual([`run ${A}`, `run ${B}`, 'reloaded', 'notice'])
  })

  it('says "1 track" for a single reset', async () => {
    expect(await runRetry([['retry']], async () => ({ reset: 1 }), async () => {})).toBe(
      '1 track will download on the next sync.',
    )
  })

  it('ignores selected tracks that are no longer failed', () => {
    const selected = new Set([trackKey(t(A, 'a2')), trackKey(t(B, 'b3'))])
    expect(retryCommands(tracks, selected)).toEqual([])
  })
})
