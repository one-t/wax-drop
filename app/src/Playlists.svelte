<script lang="ts">
  // Playlists screen (task 6.2; desktop-app spec: "Playlist management"). Add a playlist (the link is
  // checked with `playlist probe` and its title suggested as the label), edit a playlist's label and
  // track limit, and remove one (its files stay on disk). Every change goes through the engine.
  import { engineDo, engineJson, probePlaylist, type ConfigShow, type Probe } from './engine'
  import { artGradient } from './lists'

  let { onChange }: { onChange?: () => void } = $props()

  type Playlist = ConfigShow['playlists'][number]

  let playlists = $state<Playlist[]>([])
  let loadError = $state('')

  async function load() {
    try {
      playlists = (await engineJson<ConfigShow>(['config', 'show', '--json'])).playlists
      loadError = ''
    } catch (e) {
      loadError = message(e)
    }
  }
  load()

  const message = (e: unknown) => String(e instanceof Error ? e.message : e)
  const limitText = (n: number) => (n ? `newest ${n} videos` : 'all videos')

  // Search in the list (task 6.10).
  let query = $state('')
  const rows = $derived(playlists.filter((p) => p.label.toLowerCase().includes(query.trim().toLowerCase())))

  /** Empty means 0 (all videos); otherwise a whole number of 0 or more, else null. */
  function parseLimit(text: string | number): number | null {
    const s = String(text ?? '').trim()
    if (!s) return 0
    return /^\d+$/.test(s) ? Number(s) : null
  }

  // ---- add
  let url = $state('')
  let probe = $state<Probe | null>(null)
  let label = $state('')
  let limit = $state('')
  let addError = $state('')
  let added = $state('')
  let busy = $state(false)

  async function check() {
    busy = true
    addError = ''
    added = ''
    probe = null
    try {
      const result = await probePlaylist(url.trim())
      const same = result.ok ? playlists.find((p) => p.url === result.url) : undefined
      if (!result.ok) addError = result.reason
      else if (same) addError = `That playlist is already added, as "${same.label}".`
      else {
        probe = result
        label = result.title
        limit = ''
      }
    } catch (e) {
      addError = message(e)
    } finally {
      busy = false
    }
  }

  async function add() {
    if (!probe?.ok) return
    const max = parseLimit(limit)
    if (max === null) {
      addError = 'The track limit must be a whole number (leave it empty for all videos).'
      return
    }
    busy = true
    addError = ''
    try {
      await engineDo(['playlist', 'add', probe.url, '--label', label.trim(), '--max-tracks', String(max)])
      added = label.trim()
      url = ''
      probe = null
      label = ''
      limit = ''
      await load()
      onChange?.()
    } catch (e) {
      addError = message(e)
    } finally {
      busy = false
    }
  }

  // ---- edit / remove (one row at a time)
  let editing = $state<string | null>(null)
  let editLabel = $state('')
  let editLimit = $state('')
  let removing = $state<string | null>(null)
  let rowError = $state('')

  function startEdit(p: Playlist) {
    editing = p.url
    removing = null
    rowError = ''
    editLabel = p.label
    editLimit = p.max_tracks ? String(p.max_tracks) : ''
  }

  async function saveEdit(p: Playlist) {
    const max = parseLimit(editLimit)
    if (max === null) {
      rowError = 'The track limit must be a whole number (leave it empty for all videos).'
      return
    }
    const args = ['playlist', 'edit', p.url]
    if (editLabel.trim() !== p.label) args.push('--label', editLabel.trim())
    if (max !== p.max_tracks) args.push('--max-tracks', String(max))
    if (args.length === 3) {
      editing = null
      return
    }
    busy = true
    rowError = ''
    try {
      await engineDo(args)
      editing = null
      await load()
      onChange?.()
    } catch (e) {
      rowError = message(e)
    } finally {
      busy = false
    }
  }

  function startRemove(p: Playlist) {
    removing = p.url
    editing = null
    rowError = ''
  }

  async function confirmRemove(p: Playlist) {
    busy = true
    rowError = ''
    try {
      await engineDo(['playlist', 'remove', p.url])
      removing = null
      await load()
      onChange?.()
    } catch (e) {
      rowError = message(e)
    } finally {
      busy = false
    }
  }
</script>

<main class="page fill">
  <div class="top">
    <div>
      <h1>Playlists</h1>
      <div class="sub">
        {#if playlists.length}
          {playlists.length} playlist{playlists.length === 1 ? '' : 's'}. Each one gets its own folder in your music folder.
        {:else}
          The YouTube playlists Wax Drop keeps in your music folder.
        {/if}
      </div>
    </div>
    {#if playlists.length > 1}
      <input class="search" type="search" placeholder="Find a playlist…" bind:value={query} data-playlist-search />
    {/if}
  </div>

  <section class="card add" data-add-section>
    <h2>Add a playlist</h2>
    <p class="muted">Paste a link to a public YouTube playlist (in YouTube: Share › Copy link).</p>
    <div class="line">
      <input
        class="input grow"
        data-playlist-url
        bind:value={url}
        placeholder="https://www.youtube.com/playlist?list=…"
        spellcheck="false"
        oninput={() => {
          probe = null
          addError = ''
        }}
      />
      <button class="btn" data-probe onclick={check} disabled={busy || !url.trim()}>Check</button>
    </div>
    {#if busy && !probe && !editing && !removing}<p class="muted">Checking with YouTube…</p>{/if}
    {#if addError}<p class="bad" data-playlist-error>{addError}</p>{/if}
    {#if probe?.ok}
      <p data-probe-ok>Found <b>{probe.title}</b> ({probe.count} videos).</p>
      <div class="line">
        <label class="grow">Folder name <input class="input grow" data-playlist-label bind:value={label} /></label>
        <label>
          Keep only the newest
          <input class="input num" data-playlist-limit bind:value={limit} placeholder="all" inputmode="numeric" />
          videos
        </label>
        <button class="btn primary" data-add-playlist onclick={add} disabled={busy || !label.trim()}>Add playlist</button>
      </div>
    {/if}
    {#if added}<p class="good" data-added>Added {added}. It downloads on the next sync.</p>{/if}
  </section>

  <section class="scroll" data-playlist-list>
    {#if loadError}
      <p class="bad empty">The sync engine did not answer: {loadError}</p>
    {:else if !playlists.length}
      <p class="muted empty" data-no-playlists>No playlists yet. Add one above.</p>
    {:else}
      {#each rows as p (p.url)}
        <div class="entry" data-playlist-row={p.label}>
          {#if editing === p.url}
            <div class="form">
              <div class="line">
                <label class="grow">Folder name <input class="input grow" data-edit-label bind:value={editLabel} /></label>
                <label>
                  Keep only the newest
                  <input class="input num" data-edit-limit bind:value={editLimit} placeholder="all" inputmode="numeric" />
                  videos
                </label>
              </div>
              <p class="muted small">A new name renames the folder and updates the MP3 tags on the next sync.</p>
              <div class="buttons">
                <button class="btn small" onclick={() => (editing = null)} disabled={busy}>Cancel</button>
                <button class="btn small primary" data-save-edit onclick={() => saveEdit(p)} disabled={busy || !editLabel.trim()}>
                  Save
                </button>
              </div>
            </div>
          {:else}
            <div class="item">
              <div class="art" style:background={artGradient(p.label)}></div>
              <div class="grow">
                <div class="ellipsis"><b>{p.label}</b> <span class="muted">· {limitText(p.max_tracks)}</span></div>
                <div class="muted small ellipsis">{p.url}</div>
              </div>
              <button class="btn small" data-edit onclick={() => startEdit(p)} disabled={busy}>Edit</button>
              <button class="btn small" data-remove onclick={() => startRemove(p)} disabled={busy}>Remove</button>
            </div>
            {#if removing === p.url}
              <div class="callout" data-remove-confirm>
                <p>Stop syncing <b>{p.label}</b>? Its folder and MP3s stay where they are.</p>
                <div class="buttons">
                  <button class="btn small" onclick={() => (removing = null)} disabled={busy}>Keep it</button>
                  <button class="btn small primary" data-confirm-remove onclick={() => confirmRemove(p)} disabled={busy}>
                    Remove playlist
                  </button>
                </div>
              </div>
            {/if}
          {/if}
          {#if rowError && (editing === p.url || removing === p.url)}
            <p class="bad row-error" data-row-error>{rowError}</p>
          {/if}
        </div>
      {:else}
        <p class="muted empty">No playlists match.</p>
      {/each}
    {/if}
  </section>
</main>

<style>
  .add {
    flex: none;
  }
  .add p {
    margin: 0 0 10px;
  }
  .line {
    display: flex;
    gap: 10px;
    align-items: center;
    flex-wrap: wrap;
  }
  .add .line + p {
    margin-top: 10px;
  }
  label {
    display: flex;
    align-items: center;
    gap: 8px;
    white-space: nowrap;
  }
  .num {
    width: 4.5em;
  }
  /* The list fills the rest of the window and scrolls inside it. */
  [data-playlist-list] {
    min-height: 200px;
  }
  .entry {
    border-top: 1px solid var(--line);
  }
  .entry:first-child {
    border-top: 0;
  }
  .entry .item {
    border-top: 0;
  }
  .art {
    flex: none;
    width: 32px;
    height: 32px;
    border-radius: 50%;
    position: relative;
  }
  /* The record's centre hole. */
  .art::after {
    content: '';
    position: absolute;
    inset: 12px;
    border-radius: 50%;
    background: var(--card);
  }
  .form {
    padding: 12px 16px;
    background: rgba(255, 255, 255, 0.02);
  }
  .form p {
    margin: 8px 0;
  }
  .callout {
    margin: 0 16px 10px;
  }
  .row-error {
    margin: 0 16px 10px;
  }
</style>
