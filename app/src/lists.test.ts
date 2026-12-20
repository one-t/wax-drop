import { describe, expect, it } from 'vitest'
import type { PlaylistStatus } from './engine'
import { artGradient, homeList, isComplete, needsAttention, pill, progress, sortLibrary, summary, totals } from './lists'

const p = (label: string, total: number, downloaded: number, extra: Partial<PlaylistStatus> = {}): PlaylistStatus => ({
  url: `https://www.youtube.com/playlist?list=${label}`,
  label,
  max_tracks: 0,
  synced: true,
  total,
  downloaded,
  pending: total - downloaded - (extra.failed ?? 0),
  failed: 0,
  orphaned: 0,
  ...extra,
})

const house = p('house', 40, 40)
const techno = p('Techno', 3200, 3190, { failed: 6 })
const dub = p('Dub', 10, 8, { orphaned: 2, pending: 0 })
const fresh = p('Ambient', 0, 0, { synced: false, pending: 0 })
const all = [house, techno, dub, fresh]

describe('Home list', () => {
  it('sums the stat cards', () => {
    expect(summary(all)).toEqual({
      playlists: 4,
      downloaded: 3238,
      total: 3250,
      percent: 99.6,
      failed: 6,
      failedPlaylists: 1,
    })
    expect(summary([]).percent).toBeNull()
    expect(totals(all)).toEqual({ total: 3250, downloaded: 3238, pending: 4, failed: 6, orphaned: 2 })
  })

  it('searches names case-insensitively', () => {
    expect(homeList(all, '  TECH ', 'all', 'yours').map((x) => x.label)).toEqual(['Techno'])
  })

  it('filters needs attention (failed or removed) and complete', () => {
    expect(homeList(all, '', 'attention', 'yours').map((x) => x.label)).toEqual(['Techno', 'Dub'])
    expect(homeList(all, '', 'complete', 'yours').map((x) => x.label)).toEqual(['house'])
    expect(needsAttention(fresh)).toBe(false)
    expect(isComplete(fresh)).toBe(false)
  })

  it('orders by your order, A-Z or largest', () => {
    expect(homeList(all, '', 'all', 'yours').map((x) => x.label)).toEqual(['house', 'Techno', 'Dub', 'Ambient'])
    expect(homeList(all, '', 'all', 'name').map((x) => x.label)).toEqual(['Ambient', 'Dub', 'house', 'Techno'])
    expect(homeList(all, '', 'all', 'size').map((x) => x.label)).toEqual(['Techno', 'house', 'Dub', 'Ambient'])
  })

  it('picks the pill: failed, removed, not synced, to do, up to date', () => {
    expect(pill(techno)).toEqual({ kind: 'fail', text: '6 failed' })
    expect(pill(dub)).toEqual({ kind: 'rem', text: '2 removed' })
    expect(pill(fresh)).toEqual({ kind: 'rem', text: 'Not synced yet' })
    expect(pill(p('Half', 10, 4))).toEqual({ kind: 'rem', text: '6 to do' })
    expect(pill(house)).toEqual({ kind: 'done', text: 'Up to date' })
  })

  it('draws progress and a stable art gradient', () => {
    expect(progress(dub)).toBe(80)
    expect(progress(fresh)).toBe(0)
    expect(artGradient('Techno')).toBe(artGradient('Techno'))
    expect(artGradient('Techno')).toMatch(/^radial-gradient\(/)
  })
})

describe('Library sort', () => {
  it('puts the most failures first by default and keeps your order on ties', () => {
    const a = p('A', 5, 5)
    const b = p('B', 5, 3, { failed: 2 })
    const c = p('C', 5, 5)
    expect(sortLibrary([a, b, c], 'failed').map((x) => x.label)).toEqual(['B', 'A', 'C'])
  })

  it('sorts names A-Z and numbers largest first', () => {
    expect(sortLibrary(all, 'label').map((x) => x.label)).toEqual(['Ambient', 'Dub', 'house', 'Techno'])
    expect(sortLibrary(all, 'orphaned')[0].label).toBe('Dub')
    expect(sortLibrary(all, 'total')[0].label).toBe('Techno')
  })
})
