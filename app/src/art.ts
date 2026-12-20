// Fix cover art logic (task 6.8; desktop-app spec: "Fix missing cover art"). A `fix-art --events`
// job checks every finished MP3 and embeds the video's thumbnail where there is none.
import type { SyncView } from './sync'

const files = (n: number) => `${n} file${n === 1 ? '' : 's'}`

/** Progress while the job runs, e.g. "Checked 3 of 40 files…". */
export function artProgress(v: SyncView): string {
  return v.total ? `Checked ${v.items.length} of ${files(v.total)}…` : 'Looking for MP3s…'
}

export type ArtResult = {
  checked: number
  updated: number
  failed: { path: string; message: string }[]
  cancelled: boolean
  /** Set when the engine stopped before reporting (e.g. it could not start). */
  error: string
}

/** What the finished fix-art job did (null while it runs or for other jobs). */
export function artResult(v: SyncView): ArtResult | null {
  if (v.command !== 'fix-art' || !v.end) return null
  const last = v.log.filter((l) => l.trim()).pop() ?? ''
  return {
    checked: v.items.length,
    updated: v.items.filter((i) => i.ok && i.updated).length,
    failed: v.items.filter((i) => !i.ok).map((i) => ({ path: i.path, message: i.message ?? '' })),
    cancelled: v.finished?.cancelled === true || v.end.cancelled,
    error: v.finished ? '' : last.replace(/^Error:\s*/, '') || `The engine stopped with exit code ${v.end.code}.`,
  }
}

export function artText(r: ArtResult): string {
  if (r.error) return `Cover art was not fixed. ${r.error}`
  if (!r.checked && !r.cancelled) return 'No downloaded MP3s to check yet.'
  let text = `Added cover art to ${files(r.updated)}.`
  const had = r.checked - r.updated - r.failed.length
  if (had) text += ` ${files(had)} already had art.`
  if (r.failed.length) text += ` ${files(r.failed.length)} failed (listed in the error log).`
  if (r.cancelled) text += ' Stopped before the end.'
  return text
}
