// Track list logic (task 6.5): search and display helpers, kept free of Svelte and Tauri.
import type { Track } from './library'

/** Tracks whose title or artist contains the query, ignoring case; an empty query keeps all. */
export function filterTracks(tracks: Track[], query: string): Track[] {
  const q = query.trim().toLowerCase()
  if (!q) return tracks
  return tracks.filter((t) => t.title.toLowerCase().includes(q) || t.artist.toLowerCase().includes(q))
}

export const statusText: Record<Track['status'], string> = {
  downloaded: 'Downloaded',
  pending: 'To do',
  failed: 'Failed',
  orphaned: 'Removed from playlist',
}

/** The download date as a short local date (e.g. "Dec 19, 2026"), or "" when there is none. */
export function shortDate(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })
}

/** The name of the system file manager on this OS (`app_info().os`). */
export const fileManager = (os: string) => (os === 'macos' ? 'Finder' : os === 'windows' ? 'Explorer' : 'the file manager')
