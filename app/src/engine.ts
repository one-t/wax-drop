// Typed calls into the Rust side. Queries and config edits go through `engine_run`, which runs one
// engine command and returns its exit code and output (docs/engine-interface.md).
import { invoke } from '@tauri-apps/api/core'

export type EngineOutput = { code: number | null; stdout: string; stderr: string }

export type AppSettings = {
  daily_sync: boolean
  sync_hour: number
  launch_at_login: boolean
  last_scheduled_run: number | null
  setup_done: boolean
}

export type AppInfo = { os: string; default_music_folder: string }

export type ConfigShow = {
  path: string
  exists: boolean
  output_dir: string
  download_delay_seconds: number
  workers: number
  playlists: { url: string; label: string; max_tracks: number }[]
}

export type PlaylistStatus = {
  url: string
  label: string
  max_tracks: number
  synced: boolean
  total: number
  downloaded: number
  pending: number
  failed: number
  orphaned: number
}

export type Probe = { ok: true; url: string; title: string; count: number } | { ok: false; url: string; reason: string }

export type ScheduleStatus = { installed: boolean; active: boolean; hour: number | null }

export const engine = (args: string[]) => invoke<EngineOutput>('engine_run', { args })

/** The engine's last stderr line without the `Error: ` prefix, for showing to the user. */
export function errorText(out: EngineOutput): string {
  const lines = out.stderr.split('\n').filter((l) => l.trim())
  const last = lines.length ? lines[lines.length - 1].trim() : ''
  return last.replace(/^Error:\s*/, '') || `The sync engine stopped with exit code ${out.code}.`
}

/** Runs a `--json` command; throws the engine's error message on a non-zero exit. */
export async function engineJson<T>(args: string[]): Promise<T> {
  const out = await engine(args)
  if (out.code !== 0) throw new Error(errorText(out))
  return JSON.parse(out.stdout) as T
}

/** Runs a config-changing command; throws the engine's error message on a non-zero exit. */
export async function engineDo(args: string[]): Promise<string> {
  const out = await engine(args)
  if (out.code !== 0) throw new Error(errorText(out))
  return out.stdout.trim()
}

/** `playlist probe --json` prints JSON for every outcome except missing tools (exit 2). */
export async function probePlaylist(url: string): Promise<Probe> {
  const out = await engine(['playlist', 'probe', url, '--json'])
  if (out.stdout.trim()) return JSON.parse(out.stdout) as Probe
  return { ok: false, url, reason: errorText(out) }
}

export const getSettings = () => invoke<AppSettings>('settings_get')
export const saveSettings = (settings: AppSettings) => invoke<void>('settings_set', { settings })
export const appInfo = () => invoke<AppInfo>('app_info')
export const pickFolder = (start: string) => invoke<string | null>('pick_folder', { start })
export const makeFolder = (path: string) => invoke<void>('make_folder', { path })
/** Opens Finder/Explorer with this downloaded file selected. */
export const revealFile = (path: string) => invoke<void>('reveal_file', { path })
/** Opens the "How to open" steps (download page) in the browser; first-run's unsigned-app note (#19). */
export const openGuide = () => invoke<void>('open_guide')
