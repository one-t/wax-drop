// What the Sync screen shows, built from the job runner's `job` events (task 6.3). A sync started
// with `--events` prints one JSON object per stdout line (docs/engine-interface.md); human output
// goes to stderr. Kept free of Svelte and Tauri so it can be unit-tested.

export type JobEvent =
  | { kind: 'line'; stream: 'stdout' | 'stderr'; line: string }
  | { kind: 'finished'; code: number | null; cancelled: boolean; killed: boolean }

export type TrackRow = {
  video_id: string
  title: string
  label: string
  /** `stopped`: the job ended while it was downloading; the engine keeps it pending. */
  status: 'downloading' | 'done' | 'failed' | 'stopped'
  message?: string
  seconds?: number
}

export type RunSummary = { downloaded: number; failed: number; enumeration_errors: number; cancelled: boolean }

export type SyncView = {
  /** The engine command of this job: `sync`, or `redownload` from the Track list (task 6.5). */
  command: string
  running: boolean
  /** Cancel was asked for and the job has not finished yet. */
  cancelling: boolean
  /** Playlists in this run (`run_started`) and how many have started so far. */
  playlists: number
  playlistsStarted: number
  playlist: string | null
  /** Tracks to download in the playlists enumerated so far. */
  pending: number
  tracks: TrackRow[]
  playlistErrors: { label: string; message: string }[]
  summary: RunSummary | null
  end: Extract<JobEvent, { kind: 'finished' }> | null
  /** stderr lines (human output and errors), for the details view. */
  log: string[]
  /** stdout lines that are not events, e.g. the `--json` result of `redownload`. */
  output: string[]
  /** Per-file results of a `prune` (task 6.7) or `fix-art` job: `item_done` / `item_failed`. */
  items: { path: string; ok: boolean; message?: string; updated?: boolean }[]
  /** Files a `fix-art` job checks (`job_started`), for its progress (task 6.8). */
  total: number
  /** The `job_finished` event of a `prune` or `fix-art` job, once it has arrived. */
  finished: Record<string, unknown> | null
  /** Why the last Sync now did not start (e.g. another job is running). */
  startError: string
}

const LOG_LINES = 500

export function newSyncView(): SyncView {
  return {
    command: 'sync',
    running: false,
    cancelling: false,
    playlists: 0,
    playlistsStarted: 0,
    playlist: null,
    pending: 0,
    tracks: [],
    playlistErrors: [],
    summary: null,
    end: null,
    log: [],
    output: [],
    items: [],
    total: 0,
    finished: null,
    startError: '',
  }
}

/** Tracks still to go: pending in the playlists enumerated so far minus the finished ones. */
export function remaining(v: SyncView): number {
  const finished = v.tracks.filter((t) => t.status === 'done' || t.status === 'failed').length
  return Math.max(0, v.pending - finished)
}

/** The Sync screen's stat cards (task 6.10): tracks done and failed, and how far along the run is. */
export function trackCounts(v: SyncView): { done: number; failed: number; percent: number } {
  const done = v.tracks.filter((t) => t.status === 'done').length
  const failed = v.tracks.filter((t) => t.status === 'failed').length
  const percent = v.pending ? Math.min(100, Math.round(((done + failed) / v.pending) * 100)) : 0
  return { done, failed, percent }
}

/** Clears the view for a new job and marks it running. */
export function startView(v: SyncView, command = 'sync'): void {
  Object.assign(v, newSyncView(), { command, running: true })
}

export type RedownloadResult = { ok: boolean; label?: string; path?: string; message?: string }

/** The result `redownload --json` printed, once that job has finished (null otherwise). */
export function redownloadResult(v: SyncView): RedownloadResult | null {
  if (v.command !== 'redownload' || !v.end) return null
  try {
    return JSON.parse(v.output.join('\n')) as RedownloadResult
  } catch {
    const last = v.log.filter((l) => l.trim()).pop()
    return { ok: false, message: last?.replace(/^Error:\s*/, '') || `The re-download stopped with exit code ${v.end.code}.` }
  }
}

/** Applies one job event to the view (mutates it, so a Svelte `$state` proxy updates in place). */
export function applyJobEvent(v: SyncView, event: JobEvent): void {
  if (event.kind === 'finished') {
    v.end = event
    v.running = false
    v.cancelling = false
    // A track still downloading when the job ends (cancelled or stopped) stays pending in the engine.
    for (const t of v.tracks) if (t.status === 'downloading') t.status = 'stopped'
    return
  }
  // The first line after a finished job (e.g. a sync started from the tray) starts a new view.
  if (v.end || !v.running) startView(v)
  if (event.stream === 'stderr') {
    v.log.push(event.line)
    if (v.log.length > LOG_LINES) v.log.splice(0, v.log.length - LOG_LINES)
    return
  }
  let e: Record<string, unknown>
  try {
    e = JSON.parse(event.line)
  } catch {
    v.log.push(event.line)
    v.output.push(event.line)
    return
  }
  const str = (k: string) => String(e[k] ?? '')
  const num = (k: string) => Number(e[k] ?? 0)
  const track = () => {
    let t = v.tracks.find((t) => t.video_id === str('video_id'))
    if (!t) {
      t = { video_id: str('video_id'), title: str('title'), label: str('label'), status: 'downloading' }
      v.tracks.push(t)
    }
    return t
  }
  switch (e.type) {
    case 'run_started':
      v.playlists = num('playlists')
      break
    case 'playlist_started':
      v.playlistsStarted++
      v.playlist = str('label')
      break
    case 'playlist_enumerated':
      v.pending += num('pending')
      break
    case 'playlist_error':
      v.playlistErrors.push({ label: str('label'), message: str('message') })
      break
    case 'track_started':
      track().status = 'downloading'
      break
    case 'track_done': {
      const t = track()
      t.status = 'done'
      t.seconds = num('seconds')
      break
    }
    case 'track_failed': {
      const t = track()
      t.status = 'failed'
      t.message = str('message')
      break
    }
    case 'run_finished':
      v.summary = {
        downloaded: num('downloaded'),
        failed: num('failed'),
        enumeration_errors: num('enumeration_errors'),
        cancelled: e.cancelled === true,
      }
      break
    case 'job_started':
      v.total = num('total')
      break
    case 'item_done':
      v.items.push({ path: str('path'), ok: true, updated: e.updated === true })
      break
    case 'item_failed':
      v.items.push({ path: str('path'), ok: false, message: str('message') })
      break
    case 'job_finished':
      v.finished = e
      break
  }
}
