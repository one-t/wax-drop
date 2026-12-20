// Logs screen logic (task 6.6), kept free of Svelte and Tauri. `logs --json` returns the end of
// sync.log and errors.log (docs/engine-interface.md); during a sync the job's own lines are added.
import type { SyncView } from './sync'

export type ErrorEntry = { time: string | null; track: string | null; title: string | null; message: string }
export type Logs = { sync: string[]; errors: ErrorEntry[] }

/** Lines fetched from the engine (one call returns this many of each log). */
export const LOG_LINES = 500

/** An error-log time as a local date and time, or "" when the line had none. */
export function entryTime(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

/** What an error is about: the track's title when known, else its ID (or e.g. "yt-dlp update"). */
export const entryTrack = (e: ErrorEntry) => e.title || e.track || ''

/** The sync log with the running sync's lines added, newest last. The engine writes the same lines
 *  to sync.log, so they are only added while the sync runs (after it, the log is read again). If
 *  the log was read while this sync ran, its part of the file (from the last "Sync started" header)
 *  is replaced by the live lines so nothing shows twice. */
export function syncLines(logs: Logs, job: SyncView, readDuringSync = false): string[] {
  if (!(job.running && job.command === 'sync')) return logs.sync
  let file = logs.sync
  if (readDuringSync) {
    const header = file.findLastIndex((l) => l.startsWith('--- Sync started'))
    if (header >= 0) file = file.slice(0, header + 1)
  }
  return [...file, ...job.log]
}

/** The error log with the running sync's failed tracks added, newest last (a failure the log read
 *  already holds is not added twice). */
export function errorEntries(logs: Logs, job: SyncView): ErrorEntry[] {
  if (!(job.running && job.command === 'sync')) return logs.errors
  const inFile = new Set(logs.errors.map((e) => `${e.track}\n${e.message}`))
  const live = job.tracks
    .filter((t) => t.status === 'failed' && !inFile.has(`${t.video_id}\n${t.message ?? ''}`))
    .map((t) => ({ time: null, track: t.video_id, title: t.title, message: t.message ?? '' }))
  return [...logs.errors, ...live]
}
