<script lang="ts">
  // Library screen (task 6.4; desktop-app spec: "Library status and retry"). Per-playlist counts,
  // the failed tracks with their last error, and retry of all or selected failed tracks. Retried
  // tracks become pending and download on the next sync.
  import { engineJson, type ConfigShow, type PlaylistStatus } from './engine'
  import FixArt from './FixArt.svelte'
  import { job } from './job.svelte'
  import { failedByPlaylist, retryAllCommands, retryCommands, runRetry, trackKey, type Track } from './library'
  import { sortLibrary, totals, type LibraryColumn } from './lists'

  let {
    refresh = 0,
    onSync,
    onFailedCount,
  }: { refresh?: number; onSync: () => void; onFailedCount?: (n: number) => void } = $props()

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

  // The counts table (task 6.10): click a column to sort, most failures first by default.
  const columns: [LibraryColumn, string, string?][] = [
    ['label', 'Playlist'],
    ['total', 'Tracks'],
    ['downloaded', 'Downloaded'],
    ['pending', 'To do'],
    ['failed', 'Failed'],
    ['orphaned', 'Removed', 'Removed from the YouTube playlist; the MP3 is still on disk'],
  ]
  let sortBy = $state<LibraryColumn>('failed')
  let query = $state('')
  const rows = $derived(
    sortLibrary(
      playlists.filter((p) => p.label.toLowerCase().includes(query.trim().toLowerCase())),
      sortBy,
    ),
  )
  const sum = $derived(totals(playlists))
  const fmt = (n: number) => n.toLocaleString()
  // The Library nav item's badge.
  $effect(() => onFailedCount?.(sum.failed))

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
      // The notice appears together with the reloaded list, never before it.
      result = await runRetry(commands, (args) => engineJson<{ reset: number }>(args), load)
      selected = new Set()
    } catch (e) {
      retryError = message(e)
    } finally {
      busy = false
    }
  }
</script>

<main class="page">
  <div class="top">
    <div>
      <h1>Library</h1>
      <div class="sub">Click a column to sort. Zeros are dimmed so the problems stand out.</div>
    </div>
    {#if playlists.length}
      <input class="search" type="search" placeholder="Find a playlist…" bind:value={query} data-library-search />
    {/if}
  </div>

  <section data-library-counts>
    {#if loadError}
      <p class="card bad">The sync engine did not answer: {loadError}</p>
    {:else if !loaded}
      <p class="card muted">Loading…</p>
    {:else if !playlists.length}
      <p class="card muted" data-library-empty>No playlists yet. Add one on the Playlists screen.</p>
    {:else}
      <div class="scroll counts">
        <table class="data">
          <thead>
            <tr>
              {#each columns as [id, name, title]}
                <th class={{ sorted: sortBy === id }} {title} aria-sort={sortBy === id ? (id === 'label' ? 'ascending' : 'descending') : undefined}>
                  <button data-sort={id} onclick={() => (sortBy = id)}>{name}</button>
                </th>
              {/each}
            </tr>
          </thead>
          <tbody>
            {#each rows as p (p.url)}
              <tr data-library-row={p.label}>
                <td><b>{p.label}</b>{#if !p.synced}<span class="muted"> · not synced yet</span>{/if}</td>
                <td>{fmt(p.total)}</td>
                <td>{fmt(p.downloaded)}</td>
                <td class={{ z: !p.pending }}>{p.pending ? fmt(p.pending) : '–'}</td>
                <td class={p.failed ? 'f' : 'z'}>{p.failed ? fmt(p.failed) : '–'}</td>
                <td class={{ z: !p.orphaned }}>{p.orphaned ? fmt(p.orphaned) : '–'}</td>
              </tr>
            {:else}
              <tr><td class="muted" colspan="6">No playlists match.</td></tr>
            {/each}
          </tbody>
          <tfoot>
            <tr data-library-totals>
              <td>All playlists</td>
              <td>{fmt(sum.total)}</td>
              <td>{fmt(sum.downloaded)}</td>
              <td class={{ z: !sum.pending }}>{sum.pending ? fmt(sum.pending) : '–'}</td>
              <td class={sum.failed ? 'f' : 'z'}>{sum.failed ? fmt(sum.failed) : '–'}</td>
              <td class={{ z: !sum.orphaned }}>{sum.orphaned ? fmt(sum.orphaned) : '–'}</td>
            </tr>
          </tfoot>
        </table>
      </div>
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
          <button class="btn" data-retry-all onclick={() => retry(retryAllCommands(tracks))} disabled={busy}>Retry all ({failedCount})</button>
          <button
            class="btn primary"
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
          <button class="btn primary" onclick={onSync} disabled={job.running}>Sync now</button>
        </div>
      {/if}
    </section>
    <FixArt />
  {/if}
</main>

<style>
  /* The counts table scrolls inside the window with its header and totals row in view. */
  .counts {
    max-height: 60vh;
    margin-bottom: 14px;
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
</style>
