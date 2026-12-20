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
  /** Why the last Sync now did not start (e.g. another job is running). */
  startError: string
}

const LOG_LINES = 500

export function newSyncView(): SyncView {
  return {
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
    startError: '',
  }
}

/** Tracks still to go: pending in the playlists enumerated so far minus the finished ones. */
export function remaining(v: SyncView): number {
  const finished = v.tracks.filter((t) => t.status === 'done' || t.status === 'failed').length
  return Math.max(0, v.pending - finished)
}

/** Clears the view for a new job and marks it running. */
export function startView(v: SyncView): void {
  Object.assign(v, newSyncView(), { running: true })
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
  }
}
