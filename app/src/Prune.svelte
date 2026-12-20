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

<main class="page fill">
  <div class="top">
    <div>
      <h1>Prune</h1>
      <div class="sub">
        Tracks that were taken out of their YouTube playlist stay in your music folder until you delete them here.
      </div>
    </div>
  </div>

  <section class="prune" data-prune>
    {#if loadError}
      <p class="card bad" data-prune-load-error>The sync engine did not answer: {loadError}</p>
    {:else if !loaded}
      <p class="card muted" data-prune-loading>Checking your playlists with YouTube…</p>
    {:else if !hasPlaylists}
      <p class="card muted" data-prune-empty>No playlists yet. Add one on the Playlists screen.</p>
    {:else}
      {#each list.errors as e (e.url)}
        <p class="bad" data-prune-playlist-error>Could not check {e.label}: {e.message}</p>
      {/each}
      {#if !list.orphans.length}
        <p class="card" data-no-orphans>Nothing to clean up: every MP3 is still in its playlist.</p>
      {:else}
        <div class="toolbar">
          <label class="toggle">
            <input type="checkbox" checked={toDelete.length === list.orphans.length} onchange={toggleAll} disabled={deleting} data-select-all />
            Select all ({list.orphans.length})
          </label>
        </div>
        <div class="scroll files">
          {#each groups as g (g.url)}
            <div class="group-head">{g.label} <span class="count">· {g.orphans.length}</span></div>
            {#each g.orphans as o (o.path)}
              <label class="item" data-orphan={o.video_id}>
                <input type="checkbox" checked={selected.has(o.video_id)} onchange={() => toggle(o.video_id)} disabled={deleting} />
                <span class="grow ellipsis" title={o.path}>{fileName(o.path)}</span>
              </label>
            {/each}
          {/each}
        </div>
        {#if confirming}
          <div class="callout" data-prune-confirm>
            <p>{confirmText(toDelete.length)}</p>
            <div class="buttons">
              <button class="btn" onclick={() => (confirming = false)}>Keep them</button>
              <button class="btn danger" data-confirm-prune onclick={prune}>Delete</button>
            </div>
          </div>
        {:else}
          <div class="buttons below">
            <button class="btn" data-prune-refresh onclick={load} disabled={loading || job.running}>Check again</button>
            <button
              class="btn primary"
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
  /* The file list fills the window and scrolls inside it; the buttons stay below it. */
  .prune {
    flex: 1;
    min-height: 0;
    display: flex;
    flex-direction: column;
  }
  .files {
    min-height: 160px;
  }
  .item {
    cursor: pointer;
  }
  .item input {
    accent-color: var(--accent);
    margin: 0;
  }
  .count {
    font-weight: 400;
  }
  .below {
    margin-top: 12px;
  }
  p {
    margin: 10px 0 0;
  }
  .callout p {
    margin: 0 0 8px;
  }
</style>
