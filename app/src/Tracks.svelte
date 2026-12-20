<script lang="ts">
  // Track list (task 6.5; desktop-app spec: "Track list"). Every tracked track of one playlist with
  // title, artist, status and download date, searchable by title or artist. A downloaded track can
  // be shown in Finder/Explorer and downloaded again (the old file stays until the new one is done).
  import { appInfo, engineJson, revealFile, type ConfigShow } from './engine'
  import { job, startRedownload } from './job.svelte'
  import type { Track } from './library'
  import { redownloadResult } from './sync'
  import { fileManager, filterTracks, shortDate, statusText } from './tracks'

  let { refresh = 0, shown: visible = true }: { refresh?: number; shown?: boolean } = $props()

  let playlists = $state<ConfigShow['playlists']>([])
  let tracks = $state<Track[]>([])
  let playlist = $state('')
  let query = $state('')
  let loaded = $state(false)
  let loadError = $state('')
  let manager = $state('Finder')
  let revealed = $state('')
  let actionError = $state('')
  // The track this screen asked to download again, until its job has finished.
  let asked = $state<Track | null>(null)

  const shown = $derived(filterTracks(tracks.filter((t) => t.playlist_url === playlist), query))
  const inPlaylist = $derived(tracks.filter((t) => t.playlist_url === playlist).length)
  const result = $derived(asked && job.command === 'redownload' ? redownloadResult(job) : null)
  const message = (e: unknown) => String(e instanceof Error ? e.message : e)

  appInfo()
    .then((info) => (manager = fileManager(info.os)))
    .catch(() => {})

  async function load() {
    try {
      const config = await engineJson<ConfigShow>(['config', 'show', '--json'])
      playlists = config.exists ? config.playlists : []
      const urls = new Set(playlists.map((p) => p.url))
      tracks = playlists.length ? (await engineJson<Track[]>(['tracks', '--json'])).filter((t) => urls.has(t.playlist_url)) : []
      if (!urls.has(playlist)) playlist = playlists[0]?.url ?? ''
      loadError = ''
    } catch (e) {
      loadError = message(e)
    } finally {
      loaded = true
    }
  }

  // Reloaded when the config changes (`refresh`), after every job, and each time the screen is
  // opened (the Library screen's retry changes statuses without a job).
  $effect(() => {
    void refresh
    void job.end
    if (visible) load()
  })

  async function reveal(t: Track) {
    actionError = ''
    revealed = ''
    try {
      await revealFile(t.path!)
      revealed = `Opened ${manager} at ${t.title}.`
    } catch (e) {
      actionError = message(e)
    }
  }

  async function redownload(t: Track) {
    actionError = ''
    revealed = ''
    asked = t
    await startRedownload(t.video_id, t.playlist_url)
    if (job.startError) {
      actionError = job.startError
      asked = null
    }
  }
</script>

<main>
  <h1>Tracks</h1>

  <section class="card" data-track-list>
    {#if loadError}
      <p class="bad">The sync engine did not answer: {loadError}</p>
    {:else if !loaded}
      <p class="muted">Loading…</p>
    {:else if !playlists.length}
      <p class="muted" data-tracks-empty>No playlists yet. Add one on the Playlists screen.</p>
    {:else}
      <div class="controls">
        {#if playlists.length > 1}
          <select bind:value={playlist} data-track-playlist aria-label="Playlist">
            {#each playlists as p (p.url)}
              <option value={p.url}>{p.label}</option>
            {/each}
          </select>
        {:else}
          <b>{playlists[0].label}</b>
        {/if}
        <input type="search" placeholder="Search title or artist" bind:value={query} data-track-search />
        <span class="muted" data-track-count>
          {query.trim() ? `${shown.length} of ${inPlaylist}` : inPlaylist} track{inPlaylist === 1 ? '' : 's'}
        </span>
      </div>

      {#if !inPlaylist}
        <p class="muted" data-no-tracks>No tracks yet. They show up here after the first sync.</p>
      {:else if !shown.length}
        <p class="muted" data-no-match>No track matches "{query.trim()}".</p>
      {:else}
        <table>
          <thead>
            <tr><th>Title</th><th>Artist</th><th>Status</th><th>Downloaded</th><th></th></tr>
          </thead>
          <tbody>
            {#each shown as t (t.video_id)}
              <tr data-track={t.video_id}>
                <td>{t.title}</td>
                <td class="muted">{t.artist}</td>
                <td class={{ bad: t.status === 'failed' }}>{statusText[t.status]}</td>
                <td class="muted">{shortDate(t.downloaded_at)}</td>
                <td class="actions">
                  {#if t.status === 'downloaded'}
                    {#if t.path}
                      <button data-reveal onclick={() => reveal(t)}>Show in {manager}</button>
                    {:else}
                      <span class="muted small" title="The MP3 is not in the music folder">File missing</span>
                    {/if}
                    <button data-redownload onclick={() => redownload(t)} disabled={job.running}>Re-download</button>
                  {/if}
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      {/if}
    {/if}
    {#if actionError}<p class="bad" data-track-error>{actionError}</p>{/if}
    {#if revealed}<p class="muted" data-revealed>{revealed}</p>{/if}
    {#if asked && job.running && job.command === 'redownload'}
      <p class="muted" data-redownloading>Downloading {asked.title} again… The old file stays until the new one is complete.</p>
    {:else if asked && result}
      <p class={{ bad: !result.ok }} data-redownload-result>
        {result.ok ? `Downloaded ${asked.title} again.` : `Re-download of ${asked.title} failed, the old file was kept. ${result.message ?? ''}`}
      </p>
    {/if}
  </section>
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
  .controls {
    display: flex;
    gap: 12px;
    align-items: center;
    margin-bottom: 12px;
  }
  input,
  select {
    background: var(--track);
    color: var(--fg);
    border: 1px solid var(--line);
    border-radius: 8px;
    padding: 6px 10px;
    font: inherit;
  }
  input {
    flex: 1;
    min-width: 0;
  }
  table {
    width: 100%;
    border-collapse: collapse;
  }
  th,
  td {
    text-align: left;
    padding: 6px 8px;
    border-bottom: 1px solid var(--line);
  }
  th {
    color: var(--muted);
    font-weight: normal;
  }
  tr:last-child td {
    border-bottom: none;
  }
  .actions {
    text-align: right;
    white-space: nowrap;
  }
  button {
    background: var(--track);
    color: var(--fg);
    border: 1px solid var(--line);
    border-radius: 8px;
    padding: 4px 10px;
    font: inherit;
    font-size: 13px;
    cursor: pointer;
  }
  button:disabled {
    opacity: 0.5;
    cursor: default;
  }
  .small {
    font-size: 12px;
  }
  .muted {
    color: var(--muted);
  }
  .bad {
    color: var(--bad);
  }
</style>
