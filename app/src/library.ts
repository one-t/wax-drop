// Library screen logic (task 6.4): the failed list from `tracks --json` and the engine calls that
// retry a selection. A track is one video in one playlist, so selections are keyed by both.

export type Track = {
  video_id: string
  playlist_url: string
  playlist_label: string
  title: string
  artist: string
  status: 'pending' | 'downloaded' | 'failed' | 'orphaned'
  downloaded_at: string | null
  path: string | null
  last_error: string | null
}

export const trackKey = (t: Pick<Track, 'playlist_url' | 'video_id'>) => `${t.playlist_url} ${t.video_id}`

/** Failed tracks grouped by playlist, in the engine's order. */
export function failedByPlaylist(tracks: Track[]): { url: string; label: string; tracks: Track[] }[] {
  const groups = new Map<string, { url: string; label: string; tracks: Track[] }>()
  for (const t of tracks) {
    if (t.status !== 'failed') continue
    let g = groups.get(t.playlist_url)
    if (!g) groups.set(t.playlist_url, (g = { url: t.playlist_url, label: t.playlist_label, tracks: [] }))
    g.tracks.push(t)
  }
  return [...groups.values()]
}

/** One `retry` command per playlist that has selected tracks; selected keys of other tracks are ignored. */
export function retryCommands(tracks: Track[], selected: Set<string>): string[][] {
  const ids = new Map<string, string[]>()
  for (const t of tracks) {
    if (t.status !== 'failed' || !selected.has(trackKey(t))) continue
    ids.set(t.playlist_url, [...(ids.get(t.playlist_url) ?? []), t.video_id])
  }
  return [...ids].map(([url, list]) => ['retry', '--url', url, '--ids', list.join(','), '--json'])
}

/**
 * Runs the retry commands, then waits for `reload` before returning the notice text, so the
 * notice never shows while the reset tracks are still listed as failed.
 */
export async function runRetry(
  commands: string[][],
  run: (args: string[]) => Promise<{ reset: number }>,
  reload: () => Promise<void>,
): Promise<string> {
  let reset = 0
  for (const args of commands) reset += (await run(args)).reset
  await reload()
  return reset === 1 ? '1 track will download on the next sync.' : `${reset} tracks will download on the next sync.`
}

/** Retry all = every failed track that is listed (tracks of removed playlists are not shown). */
export const retryAllCommands = (tracks: Track[]) =>
  retryCommands(tracks, new Set(tracks.filter((t) => t.status === 'failed').map(trackKey)))
