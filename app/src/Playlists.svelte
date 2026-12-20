<script lang="ts">
  // Playlists screen (task 6.2; desktop-app spec: "Playlist management"). Add a playlist (the link is
  // checked with `playlist probe` and its title suggested as the label), edit a playlist's label and
  // track limit, and remove one (its files stay on disk). Every change goes through the engine.
  import { engineDo, engineJson, probePlaylist, type ConfigShow, type Probe } from './engine'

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

<main>
  <h1>Playlists</h1>

  <section class="card" data-playlist-list>
    {#if loadError}
      <p class="bad">The sync engine did not answer: {loadError}</p>
    {:else if !playlists.length}
      <p class="muted" data-no-playlists>No playlists yet. Add one below.</p>
    {:else}
      <ul>
        {#each playlists as p (p.url)}
          <li data-playlist-row={p.label}>
            {#if editing === p.url}
              <div class="form">
                <label>Folder name <input data-edit-label bind:value={editLabel} /></label>
                <label>
                  Keep only the newest
                  <input data-edit-limit class="num" bind:value={editLimit} placeholder="all" inputmode="numeric" />
                  videos
                </label>
                <p class="muted small">A new name renames the folder and updates the MP3 tags on the next sync.</p>
                <div class="buttons">
                  <button onclick={() => (editing = null)} disabled={busy}>Cancel</button>
                  <button class="primary" data-save-edit onclick={() => saveEdit(p)} disabled={busy || !editLabel.trim()}>
                    Save
                  </button>
                </div>
              </div>
            {:else}
              <div class="row">
                <div class="grow">
                  <b>{p.label}</b>
                  <span class="muted">· {limitText(p.max_tracks)}</span>
                  <div class="muted small url">{p.url}</div>
                </div>
                <button data-edit onclick={() => startEdit(p)} disabled={busy}>Edit</button>
                <button data-remove onclick={() => startRemove(p)} disabled={busy}>Remove</button>
              </div>
              {#if removing === p.url}
                <div class="notice" data-remove-confirm>
                  <p>Stop syncing <b>{p.label}</b>? Its folder and MP3s stay where they are.</p>
                  <div class="buttons">
                    <button onclick={() => (removing = null)} disabled={busy}>Keep it</button>
                    <button class="primary" data-confirm-remove onclick={() => confirmRemove(p)} disabled={busy}>
                      Remove playlist
                    </button>
                  </div>
                </div>
              {/if}
            {/if}
            {#if rowError && (editing === p.url || removing === p.url)}
              <p class="bad" data-row-error>{rowError}</p>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}
  </section>

  <section class="card" data-add-section>
    <h2>Add a playlist</h2>
    <p>Paste a link to a public YouTube playlist (in YouTube: Share › Copy link).</p>
    <div class="row">
      <input
        class="grow"
        data-playlist-url
        bind:value={url}
        placeholder="https://www.youtube.com/playlist?list=…"
        spellcheck="false"
        oninput={() => {
          probe = null
          addError = ''
        }}
      />
      <button data-probe onclick={check} disabled={busy || !url.trim()}>Check</button>
    </div>
    {#if busy && !probe && !editing && !removing}<p class="muted">Checking with YouTube…</p>{/if}
    {#if addError}<p class="bad" data-playlist-error>{addError}</p>{/if}
    {#if probe?.ok}
      <p data-probe-ok>Found <b>{probe.title}</b> ({probe.count} videos).</p>
      <label>Folder name <input data-playlist-label bind:value={label} /></label>
      <label>
        Keep only the newest
        <input data-playlist-limit class="num" bind:value={limit} placeholder="all" inputmode="numeric" />
        videos
      </label>
      <button class="primary" data-add-playlist onclick={add} disabled={busy || !label.trim()}>Add playlist</button>
    {/if}
    {#if added}<p class="good" data-added>Added {added}. It downloads on the next sync.</p>{/if}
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
  ul {
    list-style: none;
    padding: 0;
    margin: 0;
  }
  li {
    padding: 10px 0;
    border-bottom: 1px solid var(--line);
  }
  li:last-child {
    border-bottom: none;
  }
  .row {
    display: flex;
    gap: 8px;
    align-items: center;
  }
  .grow {
    flex: 1;
    min-width: 0;
  }
  .url {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .small {
    font-size: 12px;
  }
  .buttons {
    display: flex;
    gap: 8px;
    justify-content: flex-end;
  }
  .notice {
    margin-top: 8px;
    padding: 8px 12px;
    border-radius: 8px;
    background: var(--accent-soft);
  }
  .notice p {
    margin: 0 0 8px;
  }
  label {
    display: block;
    margin: 8px 0;
  }
  input {
    background: var(--bg);
    color: var(--fg);
    border: 1px solid var(--line);
    border-radius: 8px;
    padding: 6px 10px;
    font: inherit;
  }
  input.num {
    width: 4em;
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
  .good {
    color: var(--good);
  }
  .bad {
    color: var(--bad);
  }
</style>
