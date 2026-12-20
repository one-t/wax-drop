// In-app updates (task 8.3): the Rust side checks for a newer signed release at startup and daily
// and reports it as `update` events. Kept free of Svelte and Tauri so it can be unit-tested.

export type UpdateStatus =
  | { state: 'none' }
  | { state: 'available'; version: string; current: string; notes: string }
  | { state: 'waiting'; version: string }
  | { state: 'downloading'; version: string; received: number; total: number }
  | { state: 'failed'; version: string; message: string }

/** What the update card says, or '' when there is nothing to show. */
export function updateText(s: UpdateStatus): string {
  switch (s.state) {
    case 'available':
      return `Wax Drop ${s.version} is available (you have ${s.current}).`
    case 'waiting':
      return `Wax Drop ${s.version} will install as soon as the current job has finished.`
    case 'downloading': {
      const percent = s.total ? Math.floor((s.received * 100) / s.total) : 0
      return `Installing Wax Drop ${s.version}: ${percent}%. Wax Drop restarts when it is done.`
    }
    case 'failed':
      return s.message
    default:
      return ''
  }
}
