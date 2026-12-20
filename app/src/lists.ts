// Home and Library list logic for the visual pass (task 6.10, design/list-redesign.html):
// summary numbers, Home's search/filter/order and status pill, Library's column sort and totals.
import type { PlaylistStatus } from './engine'

export type Totals = { total: number; downloaded: number; pending: number; failed: number; orphaned: number }

export function totals(playlists: PlaylistStatus[]): Totals {
  const t = { total: 0, downloaded: 0, pending: 0, failed: 0, orphaned: 0 }
  for (const p of playlists) {
    t.total += p.total
    t.downloaded += p.downloaded
    t.pending += p.pending
    t.failed += p.failed
    t.orphaned += p.orphaned
  }
  return t
}

/** Home's four stat cards. `percent` has one decimal, or is null when nothing is tracked yet. */
export function summary(playlists: PlaylistStatus[]) {
  const t = totals(playlists)
  return {
    playlists: playlists.length,
    downloaded: t.downloaded,
    total: t.total,
    percent: t.total ? Math.floor((t.downloaded / t.total) * 1000) / 10 : null,
    failed: t.failed,
    failedPlaylists: playlists.filter((p) => p.failed > 0).length,
  }
}

export type HomeFilter = 'all' | 'attention' | 'complete'
export type HomeOrder = 'yours' | 'name' | 'size'

/** Something to look at: failed tracks or tracks removed from the YouTube playlist. */
export const needsAttention = (p: PlaylistStatus) => p.failed > 0 || p.orphaned > 0
/** Everything downloaded and nothing failed. */
export const isComplete = (p: PlaylistStatus) => p.synced && p.failed === 0 && p.downloaded === p.total

const byName = (a: PlaylistStatus, b: PlaylistStatus) => a.label.localeCompare(b.label, undefined, { sensitivity: 'base' })

/** Home's list: case-insensitive name search, then the filter, then the order (ties keep your order). */
export function homeList(playlists: PlaylistStatus[], query: string, filter: HomeFilter, order: HomeOrder) {
  const q = query.trim().toLowerCase()
  let list = playlists.filter((p) => p.label.toLowerCase().includes(q))
  if (filter === 'attention') list = list.filter(needsAttention)
  if (filter === 'complete') list = list.filter(isComplete)
  if (order === 'name') list = [...list].sort(byName)
  if (order === 'size') list = [...list].sort((a, b) => b.total - a.total)
  return list
}

export type Pill = { kind: 'done' | 'fail' | 'rem'; text: string }

/** The status pill at the end of a Home row: failures first, then removed, then what is left to do. */
export function pill(p: PlaylistStatus): Pill {
  if (p.failed) return { kind: 'fail', text: `${p.failed.toLocaleString()} failed` }
  if (p.orphaned) return { kind: 'rem', text: `${p.orphaned.toLocaleString()} removed` }
  if (!p.synced) return { kind: 'rem', text: 'Not synced yet' }
  if (p.pending) return { kind: 'rem', text: `${p.pending.toLocaleString()} to do` }
  return { kind: 'done', text: 'Up to date' }
}

/** Downloaded share for the progress bar, 0-100. */
export const progress = (p: PlaylistStatus) => (p.total ? (p.downloaded / p.total) * 100 : 0)

/** A record-label style gradient picked from the playlist name, so each row's art stays the same. */
export function artGradient(name: string): string {
  const hues = [350, 20, 200, 260, 140, 300, 40, 180]
  let h = 0
  for (const c of name) h = (h * 31 + c.charCodeAt(0)) % 997
  const k = hues[h % hues.length]
  return `radial-gradient(circle at 35% 30%, hsl(${k} 45% 45%), hsl(${k} 50% 18%))`
}

export type LibraryColumn = 'label' | 'total' | 'downloaded' | 'pending' | 'failed' | 'orphaned'

/** Library's table order: the name A-Z, any number largest first (ties keep your order). */
export function sortLibrary(playlists: PlaylistStatus[], column: LibraryColumn): PlaylistStatus[] {
  if (column === 'label') return [...playlists].sort(byName)
  return [...playlists].sort((a, b) => b[column] - a[column])
}
