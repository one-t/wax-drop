// Prune screen logic (task 6.7; desktop-app spec: "Prune orphaned tracks"). Orphans come from
// `prune --list --json`; the selected ones are deleted by a `prune --ids ... --events` job.
import type { SyncView } from './sync'

export type Orphan = { video_id: string; playlist_url: string; playlist_label: string; path: string }
export type OrphanList = { orphans: Orphan[]; errors: { url: string; label: string; message: string }[] }

/** The file name of a path from macOS or Windows. */
export const fileName = (path: string) => path.split(/[\\/]/).pop() ?? path

/** Orphans grouped by playlist, in the engine's order. */
export function orphansByPlaylist(orphans: Orphan[]): { url: string; label: string; orphans: Orphan[] }[] {
  const groups = new Map<string, { url: string; label: string; orphans: Orphan[] }>()
  for (const o of orphans) {
    let g = groups.get(o.playlist_url)
    if (!g) groups.set(o.playlist_url, (g = { url: o.playlist_url, label: o.playlist_label, orphans: [] }))
    g.orphans.push(o)
  }
  return [...groups.values()]
}

/**
 * The files a selection deletes. `prune --ids` takes video IDs, so a selected ID deletes that
 * video's orphan in every playlist; the screen ticks all of them together and counts them all.
 */
export const selectedFiles = (orphans: Orphan[], selected: Set<string>) => orphans.filter((o) => selected.has(o.video_id))

/** The prune job for the selection, or null when nothing listed is selected. */
export function pruneArgs(orphans: Orphan[], selected: Set<string>): string[] | null {
  const ids = [...new Set(selectedFiles(orphans, selected).map((o) => o.video_id))]
  return ids.length ? ['prune', '--ids', ids.join(','), '--events'] : null
}

const files = (n: number) => `${n} file${n === 1 ? '' : 's'}`

/** The one confirmation before deleting. */
export const confirmText = (n: number) => `Delete ${files(n)} from your music folder? This can't be undone.`

export type PruneResult = {
  deleted: number
  failed: { path: string; message: string }[]
  /** Playlists YouTube could not list during the job; their files were not touched. */
  unchecked: string[]
  cancelled: boolean
  /** Set when the engine stopped before reporting (e.g. it could not start). */
  error: string
}

/** What the finished prune job did (null while it runs or for other jobs). */
export function pruneResult(v: SyncView): PruneResult | null {
  if (v.command !== 'prune' || !v.end) return null
  const failed = v.items.filter((i) => !i.ok).map((i) => ({ path: i.path, message: i.message ?? '' }))
  const last = v.log.filter((l) => l.trim()).pop() ?? ''
  return {
    deleted: v.items.filter((i) => i.ok).length,
    failed,
    unchecked: v.playlistErrors.map((e) => e.label),
    cancelled: v.finished?.cancelled === true || v.end.cancelled,
    error: v.finished ? '' : last.replace(/^Error:\s*/, '') || `The engine stopped with exit code ${v.end.code}.`,
  }
}

export function resultText(r: PruneResult): string {
  if (r.error) return `Nothing was deleted. ${r.error}`
  let text = `Deleted ${files(r.deleted)}.`
  if (r.failed.length) text += ` ${files(r.failed.length)} could not be deleted.`
  if (r.unchecked.length) text += ` YouTube could not be reached for ${r.unchecked.join(', ')}; its files were kept.`
  if (r.cancelled) text += ' Stopped before the end.'
  return text
}
