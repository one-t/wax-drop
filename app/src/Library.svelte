<script lang="ts">
  // Library screen (task 6.4; desktop-app spec: "Library status and retry"). Per-playlist counts,
  // the failed tracks with their last error, and retry of all or selected failed tracks. Retried
  // tracks become pending and download on the next sync.
  import { engineJson, type ConfigShow, type PlaylistStatus } from './engine'
  import { job } from './job.svelte'
  import { failedByPlaylist, retryAllCommands, retryCommands, trackKey, type Track } from './library'

  let { refresh = 0, onSync }: { refresh?: number; onSync: () => void } = $props()

  let playlists = $state<PlaylistStatus[]>([])
  let tracks = $state<Track[]>([])
  let loaded = $state(false)
  let loadError = $state('')
  let selected = $state(new Set<string>())
  let busy = $state(false)
  let result = $state('')
  let retryError = $state('')

  const failed = $derived(failedByPlaylist(tracks))
  const failedCount = $derived(failed.reduce((n, g) => n + g.tracks.length, 0))
  const message = (e: unknown) => String(e instanceof Error ? e.message : e)

  async function load() {
    try {
      const config = await engineJson<ConfigShow>(['config', 'show', '--json'])
      if (config.exists) {
        playlists = (await engineJson<{ playlists: PlaylistStatus[] }>(['status', '--json'])).playlists
        const urls = new Set(playlists.map((p) => p.url))
        // Only playlists that are still configured: a removed playlist's tracks are not shown.
        tracks = (await engineJson<Track[]>(['tracks', '--json'])).filter((t) => urls.has(t.playlist_url))
      } else {
        playlists = []
        tracks = []
      }
      const keys = new Set(tracks.filter((t) => t.status === 'failed').map(trackKey))
      selected = new Set([...selected].filter((k) => keys.has(k)))
      loadError = ''
    } catch (e) {
      loadError = message(e)
    } finally {
      loaded = true
    }
  }

  // Reloaded when the config changes (`refresh`) and after every job.
  $effect(() => {
    void refresh
    void job.end
    load()
  })

  function toggle(t: Track) {
    const key = trackKey(t)
    const next = new Set(selected)
    if (next.has(key)) next.delete(key)
    else next.add(key)
    selected = next
  }

  async function retry(commands: string[][]) {
    busy = true
    result = ''
    retryError = ''
    try {
      let reset = 0
      for (const args of commands) reset += (await engineJson<{ reset: number }>(args)).reset
      result = reset === 1 ? '1 track will download on the next sync.' : `${reset} tracks will download on the next sync.`
      selected = new Set()
      await load()
    } catch (e) {
      retryError = message(e)
    } finally {
      busy = false
    }
  }
</script>

<main>
  <h1>Library</h1>

  <section class="card" data-library-counts>
    {#if loadError}
      <p class="bad">The sync engine did not answer: {loadError}</p>
    {:else if !loaded}
      <p class="muted">Loading…</p>
    {:else if !playlists.length}
      <p class="muted" data-library-empty>No playlists yet. Add one on the Playlists screen.</p>
    {:else}
      <table>
        <thead>
          <tr>
            <th>Playlist</th>
            <th>Tracks</th>
            <th>Downloaded</th>
            <th>To do</th>
            <th>Failed</th>
            <th title="Removed from the YouTube playlist; the MP3 is still on disk">Removed</th>
          </tr>
        </thead>
        <tbody>
          {#each playlists as p (p.url)}
            <tr data-library-row={p.label}>
              <td><b>{p.label}</b>{#if !p.synced}<span class="muted"> · not synced yet</span>{/if}</td>
              <td>{p.total}</td>
              <td>{p.downloaded}</td>
              <td>{p.pending}</td>
              <td class={{ bad: p.failed > 0 }}>{p.failed}</td>
              <td>{p.orphaned}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    {/if}
  </section>

  {#if loaded && !loadError && playlists.length}
    <section class="card" data-failed-list>
      <h2>Failed downloads</h2>
      {#if !failedCount}
        <p class="muted" data-no-failed>Nothing failed.</p>
      {:else}
        <p class="muted">
          Tick the tracks to try again, or retry them all. They download on the next sync; YouTube sometimes
          refuses a video for a while, and some videos are gone for good.
        </p>
        {#each failed as g (g.url)}
          <h3>{g.label}</h3>
          <ul>
            {#each g.tracks as t (trackKey(t))}
              <li data-failed-track={t.video_id}>
                <label>
                  <input type="checkbox" checked={selected.has(trackKey(t))} onchange={() => toggle(t)} disabled={busy} />
                  <span class="grow">
                    {t.title}
                    {#if t.last_error}<span class="bad small error">{t.last_error}</span>{/if}
                  </span>
                </label>
              </li>
            {/each}
          </ul>
        {/each}
        <div class="buttons">
          <button data-retry-all onclick={() => retry(retryAllCommands(tracks))} disabled={busy}>Retry all ({failedCount})</button>
          <button
            class="primary"
            data-retry-selected
            onclick={() => retry(retryCommands(tracks, selected))}
            disabled={busy || !selected.size}
          >
            Retry selected{selected.size ? ` (${selected.size})` : ''}
          </button>
        </div>
      {/if}
      {#if retryError}<p class="bad" data-retry-error>{retryError}</p>{/if}
      {#if result}
        <div class="notice" data-retry-result>
          <p>{result}</p>
          <button class="primary" onclick={onSync} disabled={job.running}>Sync now</button>
        </div>
      {/if}
    </section>
  {/if}
</main>

<style>
  main {
    padding: 24px 32px;
  }
  .card {
    margin-bottom: 16px;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 12px;
    padding: 16px 20px;
  }
  table {
    width: 100%;
    border-collapse: collapse;
  }
  th,
  td {
    text-align: right;
    padding: 6px 8px;
    border-bottom: 1px solid var(--line);
  }
  th:first-child,
  td:first-child {
    text-align: left;
  }
  th {
    color: var(--muted);
    font-weight: normal;
  }
  tr:last-child td {
    border-bottom: none;
  }
  h3 {
    font-size: 14px;
    margin: 12px 0 4px;
  }
  ul {
    list-style: none;
    padding: 0;
    margin: 0;
  }
  li {
    padding: 6px 0;
    border-bottom: 1px solid var(--line);
  }
  li:last-child {
    border-bottom: none;
  }
  li label {
    display: flex;
    gap: 8px;
    align-items: flex-start;
    cursor: pointer;
  }
  .grow {
    flex: 1;
    min-width: 0;
  }
  .error {
    display: block;
  }
  .small {
    font-size: 12px;
  }
  .buttons {
    display: flex;
    gap: 8px;
    justify-content: flex-end;
    margin-top: 12px;
  }
  .notice {
    margin-top: 12px;
    padding: 8px 12px;
    border-radius: 8px;
    background: var(--accent-soft);
    display: flex;
    gap: 8px;
    align-items: center;
    justify-content: space-between;
  }
  .notice p {
    margin: 0;
  }
  button {
    background: var(--track);
    color: var(--fg);
    border: 1px solid var(--line);
    border-radius: 8px;
    padding: 6px 14px;
    font: inherit;
    cursor: pointer;
  }
  button.primary {
    background: var(--accent);
    color: var(--on-accent);
    border-color: var(--accent);
    box-shadow:
      inset 0 1px 0 rgba(255, 255, 255, 0.12),
      0 1px 2px rgba(0, 0, 0, 0.3);
  }
  button:disabled {
    opacity: 0.5;
    cursor: default;
  }
  .muted {
    color: var(--muted);
  }
  .bad {
    color: var(--bad);
  }
</style>
