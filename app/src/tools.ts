// The app's own download tools (bug #34): the Rust side downloads whatever is missing at startup
// and reports progress as `tools` events. Kept free of Svelte and Tauri so it can be unit-tested.

export type ToolsStatus =
  | { state: 'checking' }
  | { state: 'downloading'; name: string; step: number; steps: number; received: number; total: number }
  | { state: 'ready' }
  | { state: 'failed'; message: string }

/** What the tools card says, or '' when there is nothing to show. */
export function toolsText(s: ToolsStatus): string {
  switch (s.state) {
    case 'downloading': {
      const percent = s.total ? Math.floor((s.received * 100) / s.total) : 0
      const of = s.steps > 1 ? ` (${s.step} of ${s.steps})` : ''
      return `Getting Wax Drop's download tools, first start only: ${s.name}${of}, ${percent}%`
    }
    case 'failed':
      return s.message
    default:
      return ''
  }
}
