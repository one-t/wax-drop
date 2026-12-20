<script lang="ts">
  // Prune screen (task 6.7; desktop-app spec: "Prune orphaned tracks"). Lists the MP3s whose video
  // was removed from its YouTube playlist and deletes the ones the user ticks, after one
  // confirmation with the count. Listing asks YouTube for each playlist, so it runs when the screen
  // is opened (and after a job), not at start-up.
  import { engineJson, type ConfigShow } from './engine'
  import { job, startPrune } from './job.svelte'
  import { confirmText, fileName, orphansByPlaylist, pruneArgs, pruneResult, resultText, selectedFiles, type OrphanList } from './prune'

  let { shown: visible = true }: { shown?: boolean } = $props()

  let list = $state<OrphanList>({ orphans: [], errors: [] })
  let hasPlaylists = $state(false)
  let loading = $state(false)
  let loaded = $state(false)
  let loadError = $state('')
  let selected = $state(new Set<string>())
  let confirming = $state(false)
  let actionError = $state('')
  // Set when this screen started the running/last prune, so its result shows here.
  let asked = $state(false)
  // The job end this list was read after; a newer one means files may have changed.
  let readAfter: unknown = undefined

  const groups = $derived(orphansByPlaylist(list.orphans))
  const toDelete = $derived(selectedFiles(list.orphans, selected))
  const result = $derived(asked ? pruneResult(job) : null)
  const deleting = $derived(asked && job.running && job.command === 'prune')
  const message = (e: unknown) => String(e instanceof Error ? e.message : e)

  async function load() {
    loading = true
    readAfter = job.end
    try {
      const config = await engineJson<ConfigShow>(['config', 'show', '--json'])
      hasPlaylists = config.exists && config.playlists.length > 0
      list = hasPlaylists ? await engineJson<OrphanList>(['prune', '--list', '--json']) : { orphans: [], errors: [] }
      const ids = new Set(list.orphans.map((o) => o.video_id))
      selected = new Set([...selected].filter((id) => ids.has(id)))
      loadError = ''
    } catch (e) {
      loadError = message(e)
    } finally {
      loading = false
      loaded = true
    }
  }

  // Read when the screen is shown for the first time and again after every job.
  $effect(() => {
    const end = job.end
    if (visible && !loading && (!loaded || end !== readAfter)) load()
  })

  function toggle(id: string) {
    const next = new Set(selected)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    selected = next
    confirming = false
  }

  function toggleAll() {
    selected = toDelete.length === list.orphans.length ? new Set() : new Set(list.orphans.map((o) => o.video_id))
    confirming = false
  }

  async function prune() {
    const args = pruneArgs(list.orphans, selected)
    confirming = false
    actionError = ''
    if (!args) return
    asked = true
    await startPrune(args)
    if (job.startError) {
      actionError = job.startError
      asked = false
    } else selected = new Set()
  }
</script>

<main>
  <h1>Prune</h1>

  <section class="card" data-prune>
    <p class="muted">
      Tracks that were taken out of their YouTube playlist stay in your music folder until you delete them here.
    </p>
    {#if loadError}
      <p class="bad" data-prune-load-error>The sync engine did not answer: {loadError}</p>
    {:else if !loaded}
      <p class="muted" data-prune-loading>Checking your playlists with YouTube…</p>
    {:else if !hasPlaylists}
      <p class="muted" data-prune-empty>No playlists yet. Add one on the Playlists screen.</p>
    {:else}
      {#each list.errors as e (e.url)}
        <p class="bad" data-prune-playlist-error>Could not check {e.label}: {e.message}</p>
      {/each}
      {#if !list.orphans.length}
        <p data-no-orphans>Nothing to clean up: every MP3 is still in its playlist.</p>
      {:else}
        <label class="all">
          <input type="checkbox" checked={toDelete.length === list.orphans.length} onchange={toggleAll} disabled={deleting} data-select-all />
          Select all ({list.orphans.length})
        </label>
        {#each groups as g (g.url)}
          <h3>{g.label}</h3>
          <ul>
            {#each g.orphans as o (o.path)}
              <li data-orphan={o.video_id}>
                <label>
                  <input type="checkbox" checked={selected.has(o.video_id)} onchange={() => toggle(o.video_id)} disabled={deleting} />
                  <span class="grow">{fileName(o.path)}</span>
                </label>
              </li>
            {/each}
          </ul>
        {/each}
        {#if confirming}
          <div class="notice" data-prune-confirm>
            <p>{confirmText(toDelete.length)}</p>
            <div class="buttons">
              <button onclick={() => (confirming = false)}>Keep them</button>
              <button class="primary danger" data-confirm-prune onclick={prune}>Delete</button>
            </div>
          </div>
        {:else}
          <div class="buttons">
            <button data-prune-refresh onclick={load} disabled={loading || job.running}>Check again</button>
            <button
              class="primary"
              data-prune-delete
              onclick={() => (confirming = true)}
              disabled={!toDelete.length || job.running}
            >
              Delete selected{toDelete.length ? ` (${toDelete.length})` : ''}
            </button>
          </div>
        {/if}
      {/if}
      {#if loading && loaded}<p class="muted small">Checking again…</p>{/if}
    {/if}
    {#if actionError}<p class="bad" data-prune-error>{actionError}</p>{/if}
    {#if deleting}
      <p class="muted" data-pruning>Deleting… {job.items.length ? `${job.items.length} done` : ''}</p>
    {:else if result}
      <div data-prune-result>
        <p class={{ bad: !!result.error || result.failed.length > 0 }}>{resultText(result)}</p>
        {#each result.failed as f (f.path)}
          <p class="bad small">{fileName(f.path)}: {f.message}</p>
        {/each}
      </div>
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
  label {
    display: flex;
    gap: 8px;
    align-items: flex-start;
    cursor: pointer;
  }
  .all {
    color: var(--muted);
  }
  .grow {
    flex: 1;
    min-width: 0;
    overflow-wrap: anywhere;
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
  button.danger {
    background: var(--bad);
    border-color: var(--bad);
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
