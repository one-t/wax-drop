// The engine job the app is running or ran last, shared by every screen (task 6.3). Jobs can start
// from the Sync screen, Home, or the tray; the Rust job runner streams them all as `job` events.
import { invoke } from '@tauri-apps/api/core'
import { listen } from '@tauri-apps/api/event'
import { applyJobEvent, newSyncView, startView, type JobEvent } from './sync'

export const job = $state(newSyncView())

listen<JobEvent>('job', ({ payload }) => applyJobEvent(job, payload))

/** Starts a sync with live events; if it can't start, `job.startError` says why. */
export async function startSync(): Promise<void> {
  if (job.running) return
  startView(job)
  try {
    await invoke('job_start', { args: ['sync', '--events'] })
  } catch (e) {
    job.running = false
    job.startError = String(e) === 'another job is running' ? 'Another job is running. Try again when it has finished.' : String(e)
  }
}

/** Downloads one track again (Track list, task 6.5); the old file is replaced only on success. */
export async function startRedownload(videoId: string, playlistUrl: string): Promise<void> {
  if (job.running) return
  startView(job, 'redownload')
  try {
    await invoke('job_start', { args: ['redownload', videoId, '--playlist', playlistUrl, '--json'] })
  } catch (e) {
    job.running = false
    job.startError = String(e) === 'another job is running' ? 'Another job is running. Try again when it has finished.' : String(e)
  }
}

/** Deletes the selected orphaned files (Prune screen, task 6.7); `args` from `pruneArgs`. */
export async function startPrune(args: string[]): Promise<void> {
  if (job.running) return
  startView(job, 'prune')
  try {
    await invoke('job_start', { args })
  } catch (e) {
    job.running = false
    job.startError = String(e) === 'another job is running' ? 'Another job is running. Try again when it has finished.' : String(e)
  }
}

/** Embeds missing cover art into the downloaded MP3s (Library screen, task 6.8). */
export async function startFixArt(): Promise<void> {
  if (job.running) return
  startView(job, 'fix-art')
  try {
    await invoke('job_start', { args: ['fix-art', '--events'] })
  } catch (e) {
    job.running = false
    job.startError = String(e) === 'another job is running' ? 'Another job is running. Try again when it has finished.' : String(e)
  }
}

/** Asks the running job to stop: no new downloads start, running ones stop. */
export async function cancelJob(): Promise<void> {
  if (await invoke<boolean>('job_cancel')) job.cancelling = true
}
