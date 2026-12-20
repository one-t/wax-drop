<script lang="ts">
  import { invoke } from '@tauri-apps/api/core'
  import { engineJson, type ConfigShow, type PlaylistStatus } from './engine'
  import { job } from './job.svelte'
  import { artGradient, homeList, pill, progress, summary, type HomeFilter, type HomeOrder } from './lists'

  // Right after first-run setup the main window offers to sync now (task 6.1). Sync now opens the
  // Sync screen, which starts the sync and shows it (task 6.3). Layout: design/list-redesign.html
  // (task 6.10): stat cards, search, filter, order, and one compact row per playlist.
  let {
    justSetUp = false,
    refresh = 0,
    onSync,
  }: { justSetUp?: boolean; refresh?: number; onSync: () => void } = $props()

  let playlists = $state<PlaylistStatus[]>([])
  let loaded = $state(false)
  // Reloaded whenever the Playlists screen changes the config (`refresh` goes up) and after a job.
  $effect(() => {
    void refresh
    void job.end
    engineJson<ConfigShow>(['config', 'show', '--json'])
      .then((c) => (c.exists ? engineJson<{ playlists: PlaylistStatus[] }>(['status', '--json']) : { playlists: [] }))
      .then((s) => (playlists = s.playlists))
      .catch(() => {})
      .finally(() => (loaded = true))
  })

  let query = $state('')
  let filter = $state<HomeFilter>('all')
  let order = $state<HomeOrder>('yours')
  const stats = $derived(summary(playlists))
  const shown = $derived(homeList(playlists, query, filter, order))
  const fmt = (n: number) => n.toLocaleString()

  const filters: [HomeFilter, string][] = [
    ['all', 'All'],
    ['attention', 'Needs attention'],
    ['complete', 'Complete'],
  ]
  const orders: [HomeOrder, string][] = [
    ['yours', 'Your order'],
    ['name', 'A–Z'],
    ['size', 'Largest'],
  ]

  type Tool = { required: boolean; found: boolean; path: string | null; version: string | null }
  type Doctor = {
    ok: boolean
    tools: Record<string, Tool>
    tools_dir: string | null
    paths: Record<string, string>
  }

  // The engine check below the list (tasks 4.1, 5.3).
  let raw = $state('')
  let doctor = $state<Doctor | null>(null)
  let error = $state('')

  invoke<string>('engine_doctor')
    .then((out) => {
      raw = out
      doctor = JSON.parse(out)
    })
    .catch((e) => (error = String(e)))
</script>

<main class="page" data-sync-offer={playlists.length ? (justSetUp ? 'after-setup' : 'ready') : undefined}>
  <div class="top">
    <div>
      <h1>Home</h1>
      <div class="sub">
        {#if justSetUp}
          You're all set. Wax Drop will sync every day. Start the first sync now?
        {:else if playlists.length}
          {fmt(stats.total)} tracks across {fmt(stats.playlists)} playlist{stats.playlists === 1 ? '' : 's'}
        {/if}
      </div>
    </div>
    {#if playlists.length}
      <button class="btn primary" data-home-sync onclick={onSync}>Sync now</button>
    {/if}
  </div>

  {#if error}
    <section class="card" data-doctor="error">
      <h2>The sync engine did not answer</h2>
      <pre class="bad">{error}</pre>
    </section>
  {/if}

  {#if playlists.length}
    <div class="stats" data-home-stats>
      <div class="stat"><div class="n">{fmt(stats.playlists)}</div><div class="l">playlists</div></div>
      <div class="stat good"><div class="n">{fmt(stats.downloaded)}</div><div class="l">tracks downloaded</div></div>
      <div class="stat">
        <div class="n">{stats.percent === null ? '–' : `${stats.percent}%`}</div>
        <div class="l">complete</div>
      </div>
      <div class={['stat', stats.failed && 'bad']}>
        <div class="n">{fmt(stats.failed)}</div>
        <div class="l">failed{stats.failed ? ` · ${stats.failedPlaylists} playlist${stats.failedPlaylists === 1 ? '' : 's'}` : ''}</div>
      </div>
    </div>

    <div class="toolbar">
      <input class="search" type="search" placeholder="Find a playlist…" bind:value={query} data-home-search />
      <div class="seg" role="group" aria-label="Show">
        {#each filters as [id, name]}
          <button class={{ on: filter === id }} data-home-filter={id} onclick={() => (filter = id)}>{name}</button>
        {/each}
      </div>
      <div class="seg order" role="group" aria-label="Order">
        {#each orders as [id, name]}
          <button class={{ on: order === id }} data-home-order={id} onclick={() => (order = id)}>{name}</button>
        {/each}
      </div>
    </div>

    <div class="scroll list" data-home-list>
      {#each shown as p (p.url)}
        <div class="row" data-home-row={p.label}>
          <div class="art" style:background={artGradient(p.label)}></div>
          <div class="name" title={p.label}>{p.label}</div>
          <div class="bar"><i style:width="{progress(p)}%"></i></div>
          <div class="count"><b>{fmt(p.downloaded)}</b> / {fmt(p.total)}</div>
          <div class="end"><span class="pill {pill(p).kind}">{pill(p).text}</span></div>
        </div>
      {:else}
        <p class="muted empty">No playlists match.</p>
      {/each}
    </div>
  {:else if loaded}
    <section class="card">
      <p class="muted" data-home-empty>No playlists yet. Add one on the Playlists screen.</p>
    </section>
  {/if}

  <!-- The engine check (tasks 4.1, 5.3) sits below the list; CI's smoke reads it. -->
  {#if doctor}
    <section class="card engine" data-doctor={doctor.ok ? 'ok' : 'missing-tools'}>
      <h2>Engine check</h2>
      <p class="muted">Settings folder: <code>{doctor.paths.home}</code></p>
      <ul class="tools-list">
        {#each Object.entries(doctor.tools) as [name, tool]}
          <li>
            <span class={tool.found ? 'good' : tool.required ? 'bad' : 'muted'}>{tool.found ? 'found' : 'missing'}</span>
            {name}
            {#if tool.version}<span class="muted">{tool.version}</span>{/if}
          </li>
        {/each}
      </ul>
      <details open>
        <summary class="muted">doctor --json</summary>
        <pre>{raw}</pre>
      </details>
    </section>
  {:else if !error}
    <p class="muted">Checking the sync engine…</p>
  {/if}
</main>

<style>
  .order {
    margin-left: auto;
  }
  /* The list fills the window below the stats and scrolls inside it; the engine check is below. */
  .list {
    flex: none;
    height: calc(100vh - 234px);
    min-height: 200px;
  }
  .engine {
    margin-top: 14px;
  }
  .row {
    display: grid;
    grid-template-columns: 32px minmax(0, 2fr) minmax(60px, 1fr) 96px 112px;
    gap: 14px;
    align-items: center;
    padding: 7px 16px;
    border-top: 1px solid var(--line);
  }
  .row:first-child {
    border-top: 0;
  }
  .row:hover {
    background: rgba(255, 255, 255, 0.025);
  }
  .art {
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
  .name {
    font-weight: 600;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .count {
    text-align: right;
    font-variant-numeric: tabular-nums;
    color: var(--muted);
    font-size: 13px;
    white-space: nowrap;
  }
  .count b {
    color: var(--fg);
    font-weight: 600;
  }
  .end {
    text-align: right;
  }
  .empty {
    padding: 8px 16px;
  }
  .tools-list {
    list-style: none;
    padding: 0;
  }
  .tools-list li {
    padding: 4px 0;
  }
  .tools-list li span:first-child {
    display: inline-block;
    width: 5em;
  }
  pre {
    white-space: pre-wrap;
    word-break: break-all;
    font-size: 12px;
  }
</style>
