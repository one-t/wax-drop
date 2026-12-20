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
  const pillKind: Record<Track['status'], string> = { downloaded: 'done', failed: 'fail', pending: 'rem', orphaned: 'rem' }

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

<main class="page fill">
  <div class="top">
    <div>
      <h1>Tracks</h1>
      <div class="sub">Every track of one playlist. Search by title or artist.</div>
    </div>
  </div>

  <section class="list" data-track-list>
    {#if loadError}
      <p class="card bad">The sync engine did not answer: {loadError}</p>
    {:else if !loaded}
      <p class="card muted">Loading…</p>
    {:else if !playlists.length}
      <p class="card muted" data-tracks-empty>No playlists yet. Add one on the Playlists screen.</p>
    {:else}
      <div class="toolbar">
        {#if playlists.length > 1}
          <select class="input pick" bind:value={playlist} data-track-playlist aria-label="Playlist">
            {#each playlists as p (p.url)}
              <option value={p.url}>{p.label}</option>
            {/each}
          </select>
        {:else}
          <b>{playlists[0].label}</b>
        {/if}
        <input class="search" type="search" placeholder="Search title or artist…" bind:value={query} data-track-search />
        <span class="muted count" data-track-count>
          {query.trim() ? `${shown.length.toLocaleString()} of ${inPlaylist.toLocaleString()}` : inPlaylist.toLocaleString()} track{inPlaylist === 1 ? '' : 's'}
        </span>
      </div>

      {#if !inPlaylist}
        <p class="card muted" data-no-tracks>No tracks yet. They show up here after the first sync.</p>
      {:else}
        <div class="scroll">
          <table class="data text">
            <colgroup><col /><col class="c-status" /><col class="c-actions" /></colgroup>
            <thead>
              <tr><th>Track</th><th>Status</th><th></th></tr>
            </thead>
            <tbody>
              {#each shown as t (t.video_id)}
                <tr data-track={t.video_id}>
                  <td>
                    <div class="title ellipsis" title={t.title}>{t.title}</div>
                    <div class="muted small ellipsis">{t.artist}{#if t.downloaded_at}&nbsp;· {shortDate(t.downloaded_at)}{/if}</div>
                  </td>
                  <td><span class="pill {pillKind[t.status]}">{statusText[t.status]}</span></td>
                  <td class="actions">
                    {#if t.status === 'downloaded'}
                      {#if t.path}
                        <button class="btn small" data-reveal onclick={() => reveal(t)}>Show in {manager}</button>
                      {:else}
                        <span class="muted small" title="The MP3 is not in the music folder">File missing</span>
                      {/if}
                      <button class="btn small" data-redownload onclick={() => redownload(t)} disabled={job.running}>Re-download</button>
                    {/if}
                  </td>
                </tr>
              {:else}
                <tr><td class="muted" colspan="3" data-no-match>No track matches "{query.trim()}".</td></tr>
              {/each}
            </tbody>
          </table>
        </div>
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
  /* The table fills the window below the toolbar and scrolls inside it. */
  .list {
    flex: 1;
    min-height: 0;
    display: flex;
    flex-direction: column;
  }
  .list .scroll {
    min-height: 200px;
  }
  .pick {
    max-width: 260px;
  }
  .count {
    margin-left: auto;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }
  table {
    table-layout: fixed;
  }
  .c-status {
    width: 170px;
  }
  .c-actions {
    width: 250px;
  }
  .title {
    font-weight: 600;
  }
  td.actions {
    text-align: right;
    white-space: nowrap;
    vertical-align: middle;
  }
  td:nth-child(2) {
    vertical-align: middle;
  }
  p {
    margin: 10px 0 0;
  }
</style>
